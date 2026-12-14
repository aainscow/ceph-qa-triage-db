import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, failure, logged

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'yuriw-2026-07-22_00:55:43-rados-wip-yuri8-testing-20260721.164157-umbrella-distro-default-trial/384054': 'crash/client/unnamed/ceph-cli-crush-rm-core',
    'yuriw-2026-07-28_17:11:12-rados-wip-yuri3-testing-20260728.135610-main-distro-default-trial/406329': 'crash/client/unnamed/ceph-bluestore-tool-avl-assert',
    'skanta-2026-03-25_22:46:45-rados-wip-bharath8-testing-2026-03-25-1848-distro-default-trial/122164': 'crash/client/unnamed/ceph-kvstore-tool-close-db-segfault',
    'skanta-2026-04-09_03:57:47-rados-wip-bharath16-testing-2026-04-08-1405-distro-default-trial/141133': 'crash/client/unnamed/ceph-bluestore-tool-avl-inconsistent-tree',
    'skanta-2026-02-07_05:16:09-rados-wip-bharath5-testing-2026-02-06-2052-distro-default-trial/39432': 'crash/client/unnamed/ceph-bluestore-tool-vselector-sub-usage-assert',
    # Crimson osd.0 aborted on the pipeline's wrong-core assert at 06:00:43 and mon.a raised
    # OSD_DOWN at 06:01:10; teuthology ran out of disk reading the cores, so no core line
    # names ceph-osd, and the failure reason, a cluster-log line, names no program
    # (tracker 74203).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844959': 'crash/client/unnamed/crimson-pipeline-wrong-core',
    # Crimson osd.6, 10, 5, 4, 9 and 11 aborted at 05:33:44 on ECCommon.cc's ceph_assert(r == 0)
    # in ClientReadCompleter::finish_single_request: a fast read completed on the first
    # sub-read reply with all nine shards counted as read (tracker 84450). The thrasher then
    # timed out on dead osd.11's admin socket; teuthology ran out of disk reading the cores.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844893': 'crash/client/unnamed/crimson-ec-fast-read-completed-early',
}

# A crimson OSD's abort on its pipeline stage's core (tracker 74203), in a job that failed
# on the cluster-log scan and whose cores name no program. The health checks the mon raises
# when an OSD has died: its PGs cannot peer or are degraded, or it is marked down (SLOW_OPS,
# which a dead OSD's failure reports also raise, is left out, as at cluster-log/health).
DEAD_OSD_CHECKS = ('PG_AVAILABILITY', 'PG_DEGRADED', 'OSD_DOWN', 'OSD_HOST_DOWN',
                   'OSD_ROOT_DOWN')
# The health check of the cluster log's line that a failure reason quotes, and when and by
# whom that line was logged.
CHECK_OF = r'\((\w+)\)"\s*in cluster log$'
QUOTED_AT = r'^"(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)\S*\s+(\S+)'
# The daemon watchdog's report of a daemon that died by itself, with how long since it first
# saw it so: ~0s the first time.
WATCHDOG_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~(\d+)s'
OSD_NAME = r'^([\w-]+)\.osd\.(\d+)$'
# The mon's slow op for an OSD's failure report, as it logs it to stderr.
MON_FAILURE = r'oldest is osd_failure\(failed \w+ osd\.(\d+) '
# The host a command ran on, as teuthology logs the command.
RUN_ON = r'teuthology\.orchestra\.run\.([\w.-]+):> '
# The abort, as only the OSD's own log has it: the function's line, with the op and the
# stage it entered, and the assert's expression on it or on one of the next lines; then the
# crash handler's 'Aborting Got SIGABRT'.
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
ASSERTION = "Assertion `stage.core == seastar::this_shard_id()' failed"
OP_OF = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'
ABORTED = (r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \[shard \d+:\w+\] osd - '
           r'Aborting Got SIGABRT on shard \d+')
# When a crimson OSD logged a line.
OSD_TIME = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard \d+:'

# A crimson OSD's abort on a client read of an EC pool with fast_read (tracker 84450), as
# only its own log has it: ECCommon.cc's assert in ClientReadCompleter::finish_single_request.
FAST_READ_LITERAL = 'ClientReadCompleter::finish_single_request('
FAST_READ_ASSERT = (r"ECCommon\.cc:\d+ : In function '[^']*ClientReadCompleter::"
                    r"finish_single_request\(.*', ceph_assert\(r == 0\)")
# The read's completion, as ECCommon logs it just before the decode: the shards whose data it
# holds (buffers_read's maps) and the shards it counts as read (processed_read_requests).
COMPLETING = r'finish_single_request completing hoid=(\S+) res=read_result_t\(r=0\b'
READ_AND_PROCESSED = (r'buffers_read=shard_extent_map: \(.*?maps=\{(.*?)\}\), '
                      r'processed_read_requests=\{(.*?)\}')
# The read's plan: a fast read sends redundant sub-reads to every shard.
FAST_READ = r'get_min_avail_to_read_shards for_recovery: 0 do_redundant_reads: 1 '
# The PG a crimson OSD's line is about, as in 'pg[3.4s0('.
PG_OF = r'\bpg\[(\w+\.\w+)\('
# When a crimson OSD logged a line, to the millisecond.
OSD_STAMP = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),(\d+) \[shard \d+:'
# When teuthology logged a line, as its text has it.
LOGGED_AT = r'^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)'
BARK = r'daemon_watchdog:BARK! unmounting mounts and killing all daemons'
# The thrasher's give-up on an OSD's admin socket, with the OSD it waited for.
ADMIN_SOCKET = r'^Exception: timed out waiting for admin_socket to appear after osd\.(\d+) restart'
# How many lines before the assert the read's plan and its completion are looked for.
PLAN_BACK, COMPLETION_BACK = 400, 40


def dead_osds(ctx):
    """[(cluster, osd, line)]: the OSDs of the daemon watchdog's first report of daemons
    that died by themselves, and the OSD the mon first held a failure report of; at most 3."""
    found = []
    for hit in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=8):
        seen = re.search(WATCHDOG_FAILED, hit.text)
        if seen.group(2) != '0':
            break
        who = re.match(OSD_NAME, seen.group(1))
        if who:
            found.append((who.group(1), who.group(2), hit))
    reported = ctx.search('teuthology.log', MON_FAILURE, 'oldest is osd_failure(failed',
                          max_hits=1)
    if reported:
        osd = re.search(MON_FAILURE, reported[0].text).group(1)
        if all(item[1] != osd for item in found):
            found.append(('ceph', osd, reported[0]))
    return found[:3]


def osd_log(ctx, cluster, osd):
    """The archive's path of an OSD's own log, under the host the ceph task started it on
    (its start command in teuthology.log), or '': one file, without listing the archive."""
    path = f'/var/log/ceph/{cluster}-osd.{osd}.log'
    started = ctx.search('teuthology.log',
                         RUN_ON + r'.*daemon-helper \w+ .*ceph-osd .*-i ' + osd + r' 2>> '
                         + re.escape(path) + '$',
                         path, max_hits=1)
    if not started:
        return ''
    host = re.search(RUN_ON, started[0].text).group(1)
    return f'remote/{host}/log/{cluster}-osd.{osd}.log.gz'


def crimson_pipeline_wrong_core(ctx):
    """done if, in a crimson job that failed on a cluster-log health check that a dead OSD
    raises, and whose cores name no program, an OSD that died (by the daemon watchdog's
    first report or the mon's failure report) had aborted in its own log on the pipeline's
    stage.core == this_shard_id() assert in PipelineHandle::enter_maybe_sync at
    ConnectionPipeline::AwaitActive before the mon raised the check; None otherwise, such
    as when the abort came only after the warning."""
    reason = (ctx.job.reason or '').strip()
    checked = re.search(CHECK_OF, reason)
    quoted = re.match(QUOTED_AT, reason)
    if 'crimson' not in (ctx.job.description or '') or not checked or not quoted:
        return None
    check = checked.group(1)
    if check not in DEAD_OSD_CHECKS or ctx.facts.get('core') or ctx.facts.get('program'):
        return None
    raised_at = f'{quoted.group(1)} {quoted.group(2)}'
    reporter = quoted.group(3) if quoted.group(3).startswith('mon.') else 'the mon'
    warned = logged(ctx)
    for cluster, osd, reported in dead_osds(ctx):
        log = osd_log(ctx, cluster, osd)
        if not log:
            continue
        function = ctx.search(log, PIPELINE_FUNCTION, 'PipelineHandle::enter_maybe_sync(',
                              max_hits=1)
        if not function:
            continue
        crashed = function[0]
        near = list(ctx.between(max(1, crashed.line - 20), crashed.line + 3, crashed.file))
        following = [h for h in near if crashed.line <= h.line <= crashed.line + 3]
        asserted = [h for h in following if re.search(PIPELINE_ASSERT, h.text)]
        aborted = [h for h in following if h.line > crashed.line and re.search(ABORTED, h.text)]
        if not asserted and not aborted:
            continue
        if 'AwaitActive' not in crashed.text + ''.join(h.text for h in asserted[:1]):
            continue
        # When it aborted: the crash handler's line just after the assert, or else the last
        # line before the assert that says when it was logged.
        timed = [h for h in near if h.line < crashed.line and re.search(OSD_TIME, h.text)]
        shown = aborted[0] if aborted else (timed[-1] if timed else None)
        stamp = re.search(OSD_TIME, shown.text) if shown else None
        if not stamp:
            continue
        died_at = f'{stamp.group(1)} {stamp.group(2)}'
        if not died_at < raised_at:
            continue
        op = re.search(OP_OF, crashed.text)
        what = f'a {op.group(1)}' if op else 'an op'
        stage = op.group(2) if op else 'its pipeline stage'
        seen = (f'; the daemon watchdog reported osd.{osd} failed{at(reported)}'
                if 'daemon_watchdog' in reported.text else '')
        lines = [crashed]
        if asserted and asserted[0].line != crashed.line:
            lines.append(asserted[0])
        lines += aborted[:1] + [reported] + ([warned] if warned else [])
        facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                 'check': check, 'assert_function': 'PipelineHandle::enter_maybe_sync',
                 'assertion': 'stage.core == seastar::this_shard_id()',
                 'source': 'crimson/common/operation.h', 'log': log}
        if op:
            facts['op'] = op.group(1)
            facts['stage'] = op.group(2)
        return done(
            'crimson-pipeline-wrong-core',
            f'osd.{osd}, a crimson OSD, had aborted in its own log at {died_at[11:]}, before '
            f'{reporter} raised {check} at {raised_at[11:]}: "{ASSERTION}" in '
            'crimson::PipelineHandle::enter_maybe_sync (src/crimson/common/operation.h), '
            f"{what} entering {stage} on another shard than the stage's (tracker 74203). "
            f'The mon raised {check} because osd.{osd} was gone{seen}. teuthology.log does '
            'not show the crash, because a crimson OSD writes it only to its own log, and no '
            "core line names its program, so the tree took the core for a client's: the dead "
            'OSD is what failed the job',
            *lines,
            key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
            **facts,
        )
    return None


def first_reported(ctx, fail):
    """[(cluster, osd, line)] of the OSDs in the daemon watchdog's first report of daemons
    that died by themselves (~0s), if that report came before the job failed at fail."""
    found = []
    for hit in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=16):
        seen = re.search(WATCHDOG_FAILED, hit.text)
        if seen.group(2) != '0' or hit.line > fail.line:
            break
        who = re.match(OSD_NAME, seen.group(1))
        if who:
            found.append((who.group(1), who.group(2), hit))
    return found


def fast_read_abort(ctx, log):
    """What a crimson OSD's own log, log, shows of its abort on ceph_assert(r == 0) in
    ClientReadCompleter::finish_single_request, where the read it completed just before was
    a fast read (do_redundant_reads: 1, for the same PG) whose processed_read_requests counts
    shards as read that buffers_read has no data of; None otherwise."""
    asserted = ctx.search(log, FAST_READ_ASSERT, FAST_READ_LITERAL, max_hits=1)
    if not asserted:
        return None
    crashed = asserted[0]
    stamp = re.search(OSD_STAMP, crashed.text)
    if not stamp:
        return None
    near = list(ctx.between(max(1, crashed.line - PLAN_BACK), crashed.line, crashed.file))
    completing = [h for h in near if crashed.line - COMPLETION_BACK <= h.line < crashed.line
                  and re.search(COMPLETING, h.text)]
    if not completing:
        return None
    last = completing[-1]
    shards = re.search(READ_AND_PROCESSED, last.text)
    if not shards:
        return None
    read = set(re.findall(r'(\d+):\{', shards.group(1)))
    processed = set(re.findall(r'(\d+):\[', shards.group(2)))
    unread = sorted(processed - read, key=int)
    if not read or not unread:
        return None
    pg = re.search(PG_OF, last.text)
    planned = [h for h in near if h.line < last.line and re.search(FAST_READ, h.text) and
               (not pg or f'pg[{pg.group(1)}(' in h.text)]
    if not planned:
        return None
    return {'crashed': crashed, 'completing': last, 'planned': planned[-1],
            'died_at': f'{stamp.group(1)} {stamp.group(2)}',
            'order': (stamp.group(1), stamp.group(2), int(stamp.group(3))),
            'object': re.search(COMPLETING, last.text).group(1),
            'pg': pg.group(1) if pg else '',
            'read': sorted(read, key=int), 'unread': unread}


def crimson_ec_fast_read(ctx):
    """done if, in a crimson job whose cores name no program, OSDs of the daemon watchdog's
    first report of daemons that died by themselves, before the job failed, had aborted in
    their own logs, before that report, on ceph_assert(r == 0) in
    ClientReadCompleter::finish_single_request, decoding a fast read that had counted shards
    as read that never replied (tracker 84450); None otherwise."""
    if 'crimson' not in (ctx.job.description or '') or ctx.facts.get('core') or \
            ctx.facts.get('program'):
        return None
    fail = failure(ctx)
    if not fail:
        return None
    reported = first_reported(ctx, fail)
    stamp = re.match(LOGGED_AT, reported[0][2].text) if reported else None
    if not stamp:
        return None
    deadline = f'{stamp.group(1)} {stamp.group(2)}'
    found = []
    for cluster, osd, watched in reported[:6]:
        log = osd_log(ctx, cluster, osd)
        abort = fast_read_abort(ctx, log) if log else None
        if abort and abort['died_at'] <= deadline:
            found.append((abort['order'], osd, cluster, log, watched, abort))
    if not found:
        return None
    found.sort(key=lambda item: item[0])
    first = found[0]
    osd, cluster, log, watched, abort = first[1], first[2], first[3], first[4], first[5]
    dead = [item[1] for item in found]
    others = sorted(dead[1:], key=int)
    gave_up = ctx.search('teuthology.log', ADMIN_SOCKET, 'timed out waiting for admin_socket',
                         max_hits=1)
    waited = ''
    if gave_up and gave_up[0].line <= fail.line:
        waited = re.search(ADMIN_SOCKET, gave_up[0].text).group(1)
    barked = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    bark = f', and the daemon watchdog barked{at(barked[0])}' if barked else ''
    lines = [abort['crashed'], abort['completing'], abort['planned'], watched]
    if waited and waited in dead:
        lines.append(gave_up[0])
        then = (f'The OSDThrasher, which still counted osd.{waited} as live, timed out waiting '
                f'for its admin socket{at(gave_up[0])}{bark}: the job failed on that.')
    else:
        then = f'The OSDs were gone{bark}, so what the job waited for could only fail.'
    if barked:
        lines.append(barked[0])
    lines.append(fail)
    read, unread = ', '.join(abort['read']), ', '.join(abort['unread'])
    plural = 's' if len(abort['read']) > 1 else ''
    also = ('; osd.' + ', osd.'.join(others) + ' aborted the same way') if others else ''
    died, pg, what = abort['died_at'][11:], abort['pg'], abort['object']
    facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
             'assert_function': 'ClientReadCompleter::finish_single_request',
             'function_name': 'ClientReadCompleter::finish_single_request',
             'assertion': 'r == 0', 'source': 'osd/ECCommon.cc', 'log': log,
             'read_mode': 'fast_read', 'read_shards': read, 'unread_shards': unread,
             'dead_osds': ' '.join('osd.' + n for n in sorted(dead, key=int))}
    if pg:
        facts['pg'] = pg
    return done(
        'crimson-ec-fast-read-completed-early',
        f'osd.{osd}, a crimson OSD, aborted in its own log at {died} on "ceph_assert(r == 0)" '
        'in ClientReadCompleter::finish_single_request (src/osd/ECCommon.cc), decoding a '
        f'client read of {what} in PG {pg}: the read was a fast read (do_redundant_reads: 1), '
        f'and it completed with the data of shard{plural} {read} only, while '
        f'processed_read_requests already counted shards {unread} as read, so the decode had '
        f'too few chunks (tracker 84450){also}. The daemon watchdog reported them dead'
        f'{at(watched)}. {then} teuthology.log does not show the crashes, as a crimson OSD '
        "writes them only to its own log, and no core line names its program, so the tree "
        "took the cores for a client's",
        *lines,
        key='crimson OSD abort: EC fast read completed before its sub-reads replied, '
            'ClientReadCompleter::finish_single_request ceph_assert(r == 0)',
        **facts,
    )


@node('crash/client/unnamed', 'Which program crashed?')
def crash_client_unnamed(ctx):
    avl_assert = ctx.search('teuthology.log',
                            r'AvlAllocator\.cc.*FAILED ceph_assert\(offset \+ length <= uint64_t\(device_size\)\)',
                            'AvlAllocator.cc', 'offset + length')
    if avl_assert:
        expand = ctx.search('teuthology.log',
                            r'ceph-bluestore-tool\b.*bluefs-bdev-expand',
                            'ceph-bluestore-tool', 'bluefs-bdev-expand')
        return done('ceph-bluestore-tool-avl-assert',
                    'ceph-bluestore-tool bluefs-bdev-expand crashed: '
                    'FAILED ceph_assert(offset + length <= uint64_t(device_size)) in AvlAllocator.cc'
                    + (at(expand[0]) if expand else ''),
                    avl_assert[0], expand[0] if expand else None,
                    key='ceph-bluestore-tool bluefs-bdev-expand: AvlAllocator assert offset+length')
    segv = ctx.search('teuthology.log', r'stderr:\*\*\* Caught signal \(Segmentation fault\)',
                      'Caught signal (Segmentation fault)')
    if segv:
        thread = ctx.search('teuthology.log', r'thread_name:ceph-kvstore-to', 'thread_name:ceph-kvstore-to')
        iterator = ctx.search('teuthology.log', r'\(RocksDBStore::get_wholespace_iterator\(',
                              'get_wholespace_iterator')
        umount = ctx.search('teuthology.log', r'\(BlueStore::umount\(\)', 'BlueStore::umount')
        if thread and iterator and umount:
            return done('ceph-kvstore-tool-close-db-segfault',
                        f'ceph-kvstore-tool got a segmentation fault{at(segv[0])} while closing its '
                        'BlueStore: BlueStore::umount() > _close_db() > '
                        'RocksDBStore::get_wholespace_iterator, on a db that was opened with '
                        'open_db_environment()',
                        segv[0], iterator[0], umount[0],
                        key='ceph-kvstore-tool: SIGSEGV in BlueStore::umount > RocksDBStore::get_wholespace_iterator',
                        program='ceph-kvstore-tool', signal='Segmentation fault',
                        function='RocksDBStore::get_wholespace_iterator')
    avl_tree = ctx.search('teuthology.log',
                          r'AvlAllocator\.cc.*FAILED ceph_assert\(rs_before == range_tree\.end\(\) \|\| rs_before->end <= start\)',
                          'AvlAllocator.cc', 'rs_before')
    if avl_tree:
        expand = ctx.search('teuthology.log',
                            r'ceph-bluestore-tool\b.*bluefs-bdev-expand',
                            'ceph-bluestore-tool', 'bluefs-bdev-expand')
        frame = ctx.search('teuthology.log', r'BlueStore::expand_devices',
                           'BlueStore::expand_devices')
        if expand and frame:
            return done('ceph-bluestore-tool-avl-inconsistent-tree',
                        'ceph-bluestore-tool bluefs-bdev-expand crashed: FAILED '
                        'ceph_assert(rs_before == range_tree.end() || rs_before->end <= start) '
                        'in AvlAllocator::_add_to_tree, called from BlueStore::expand_devices'
                        + at(expand[0]) + ': the expanded space was added to the allocator '
                        'again after allocmap recovery had already marked it free',
                        avl_tree[0], expand[0], frame[0],
                        key='ceph-bluestore-tool bluefs-bdev-expand: AvlAllocator assert rs_before inconsistent tree')
    if re.search(r'osd-bluefs-volume-ops\.sh', ctx.job.reason or ''):
        sub_usage = ctx.search('teuthology.log',
                               r'BlueStore\.h: \d+: FAILED ceph_assert\(cur >= size_less\)',
                               'FAILED ceph_assert(cur >= size_less)')
        if sub_usage:
            drop = ctx.search('teuthology.log', r'\(BlueFS::_drop_link_DF\(', 'BlueFS::_drop_link_DF')
            frame = ctx.search('teuthology.log', r'\(BlueStore::expand_devices\(',
                               'BlueStore::expand_devices')
            if drop and frame:
                return done('ceph-bluestore-tool-vselector-sub-usage-assert',
                            'ceph-bluestore-tool bluefs-bdev-expand crashed: FAILED '
                            'ceph_assert(cur >= size_less) in '
                            'RocksDBBlueFSVolumeSelector::sub_usage' + at(sub_usage[0])
                            + ', called from BlueFS::_drop_link_DF while RocksDB deleted an obsolete '
                            'file during BlueStore::expand_devices: the volume selector had not '
                            'been updated properly after WAL recovery',
                            sub_usage[0], drop[0], frame[0],
                            key='ceph-bluestore-tool bluefs-bdev-expand: volume selector sub_usage assert cur >= size_less')
    crush_rm = ctx.search('teuthology.log',
                          r"core looks like: .* from '[^']*/ceph osd crush rm\b",
                          'core looks like', 'osd crush rm')
    if crush_rm:
        fail = failure(ctx)
        return done('ceph-cli-crush-rm-core',
                    f'the ceph command line client crashed{at(crush_rm[0])} while running '
                    '`ceph osd crush rm`: teuthology found its core, and no daemon logged '
                    'a crash; the failure reason names only the workunit',
                    crush_rm[0], fail,
                    key='ceph CLI: core dump in ceph osd crush rm',
                    program='ceph', command='osd crush rm')
    # A crimson OSD that died on its pipeline stage's core assert before the mon raised the
    # health check the job failed on (tracker 74203): its crash is only in its own log, and
    # the cores teuthology found name no program, so the tree took it for a client's.
    found = crimson_pipeline_wrong_core(ctx)
    if found:
        return found
    # Crimson OSDs that died on a fast read of an EC pool that completed before its
    # sub-reads replied (tracker 84450): their crashes are only in their own logs, and the
    # cores teuthology found name no program, so the tree took them for a client's.
    found = crimson_ec_fast_read(ctx)
    if found:
        return found
    return unknown('none of the programs this node knows crashed here')
# learned: 2026-11-30 bob-analyst, from skanta-2026-02-07_05:16:09-rados-wip-bharath5-testing-2026-02-06-2052-distro-default-trial/39432, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-30 bob-analyst, from yuriw-2026-07-22_00:55:43-rados-wip-yuri8-testing-20260721.164157-umbrella-distro-default-trial/384054, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844959, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844893, as Claude Code for aainscow, as the reviewer said
