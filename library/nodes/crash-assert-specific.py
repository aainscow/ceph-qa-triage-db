import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at

EXAMPLES = {
    'skanta-2026-09-03_10:37:47-rados-wip-bharath10-testing-20260903.050751-main-distro-default-trial/534759': 'crash/assert/specific/coroutine-obc-leak-on-interval-change',
    'jayaprakash-2026-11-19_17:04:34-rados-wip-jaya-bs-testing2-18-11-2026-distro-default-trial/773790': 'crash/assert/specific/replica-ec-checksum-async-read',
    'skanta-2026-11-22_06:55:25-rados-wip-bharath24-testing-20261121.060642-main-distro-default-trial/782961': 'crash/assert/specific/shard-reset-without-backfill-target',
}


@node('crash/assert/specific', 'What caused the assert?')
def crash_assert_specific(ctx):
    if (ctx.facts.get('source') == 'osd/PrimaryLogPG.cc'
            and ctx.facts.get('message') == 'FAILED ceph_assert(object_contexts.empty())'
            and ctx.facts.get('function') == 'virtual void PrimaryLogPG::on_flushed()'):
        who = ctx.facts.get('daemon', '')
        log = f'remote/*/log/ceph-{who}.log.gz'
        alive = ctx.search(log, r'on_flushed: object .+ obc still alive',
                           'on_flushed: object ')
        if alive:
            obj_match = re.search(r'on_flushed: object (.+) obc still alive', alive[0].text)
            obj_name = obj_match.group(1) if obj_match else '?'
            return done(
                'coroutine-obc-leak-on-interval-change',
                f'{who} asserted object_contexts.empty() in on_flushed(): '
                f'a coroutine EC op held the obc for {obj_name} across a peering '
                f'interval change without releasing it{at(alive[0])}',
                alive[0],
                key='PrimaryLogPG::on_flushed: object_contexts not empty after interval '
                    'change, coroutine EC op obc not released',
                object=obj_name,
            )
    if (ctx.facts.get('source') == 'osd/PrimaryLogPG.h'
            and ctx.facts.get('message') == 'FAILED ceph_assert(m)'
            and ctx.facts.get('function_name') == 'PrimaryLogPG::get_shard_missing'
            and ctx.facts.get('daemon_type') == 'osd'):
        who = ctx.facts.get('daemon', '')
        log = ctx.facts.get('log') or f'remote/*/log/ceph-{who}.log.gz'
        checksum = ctx.search(
            log, r'\) r=([1-9]\d*) lpr=.*do_checksum: async_read noted for (\S+)',
            'do_checksum: async_read noted')
        if checksum:
            found = re.search(r'\) r=([1-9]\d*) lpr=.*do_checksum: async_read noted for (\S+)',
                              checksum[0].text)
            replica, obj_name = found.group(1), found.group(2)
            local = ctx.search(log, r'EC local read for ' + re.escape(obj_name) + r' result=',
                               'EC local read for ')
            if local:
                return done(
                    'replica-ec-checksum-async-read',
                    f'{who} asserted in get_shard_missing(): as a replica (r={replica}) it '
                    f'served a balanced EC direct read of {obj_name} locally, and the '
                    'read\'s checksum op queued a normal async EC read, which looks at '
                    'the other shards\' missing sets that only the primary has'
                    f'{at(checksum[0])}',
                    checksum[0], local[0],
                    key='get_shard_missing: replica EC direct read with a checksum op '
                        'queued an async EC read',
                    object=obj_name,
                )
    if (ctx.facts.get('source') == 'osd/PrimaryLogPG.cc'
            and ctx.facts.get('message') == 'FAILED ceph_assert(is_backfill_target(peer))'
            and ctx.facts.get('function_name') == 'PrimaryLogPG::should_send_op'
            and ctx.facts.get('daemon_type') == 'osd'):
        who = ctx.facts.get('daemon', '')
        name = re.escape(who)
        # The cluster log's backfill starts of this OSD's PGs: (pg, osd, shard, to) -> line.
        started = ctx.search(
            'remote/*/log/ceph.log.gz',
            name + r' \(' + name + r'\) \d+ : cluster \[DBG\] \S+ starting backfill to '
            r'osd\.\d+\(\d+\) from \(\S*\] \S+ to \S+',
            'starting backfill to', max_hits=60)
        wanted = {}
        for hit in started:
            m = re.search(r'\[DBG\] (\S+) starting backfill to osd\.(\d+)\((\d+)\) from '
                          r'\(\S*\] \S+ to (\S+)', hit.text)
            if m and m.groups() not in wanted and len(wanted) < 40:
                wanted[m.groups()] = hit
        patterns = {}
        for key in wanted:
            pg, osd, shard, last = key
            peer = r'(?<!\d)' + osd + r'\(' + shard + r'\)'
            patterns[key] = (r'pg\[' + re.escape(pg) + r'\( v ' + re.escape(last) + r' .*? async=\[[^\]]*'
                             + peer + r'[^\]]*\](?! backfill=\[[^\]]*' + peer + r'[^\]]*\])')
        if patterns:
            logged = ctx.search(f'remote/*/log/ceph-{who}.log.gz', '|'.join(patterns.values()),
                                'async=[', max_hits=1)
            if logged:
                for key, pattern in patterns.items():
                    if re.search(pattern, logged[0].text):
                        pg, osd, shard, last = key
                        peer = f'osd.{osd}({shard})'
                        return done(
                            'shard-reset-without-backfill-target',
                            f'{who} asserted is_backfill_target(peer) in should_send_op: PG {pg} '
                            f'reset {peer} to empty ("starting backfill" at {last}{at(wanted[key])}) '
                            'but its own log shows that shard only as an async recovery target, '
                            f'not a backfill target{at(logged[0])}, so no backfill ran and the '
                            'first write beyond its last_backfill hit the assert',
                            wanted[key], logged[0],
                            key='should_send_op: shard reset to empty by activate but not a '
                                'backfill target',
                            pg=pg, peer=peer,
                        )
    return unknown('none of the assert causes this node knows')
# learned: 2026-11-20 Bob, from jayaprakash-2026-11-19_17:04:34-rados-wip-jaya-bs-testing2-18-11-2026-distro-default-trial/773790, as qa_triage (bob+files) said
# learned: 2026-11-23 Bob, from skanta-2026-11-22_06:55:25-rados-wip-bharath24-testing-20261121.060642-main-distro-default-trial/782961, as qa_triage (bob+files) said
