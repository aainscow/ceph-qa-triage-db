import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, logged

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'nmordech-2026-02-25_11:35:39-rados:cephadm-wip-rocky10-branch-of-the-day-2026-02-24-1771941190-distro-default-trial/69855': 'cluster-log/health/cephadm-failed-daemon-transient',
    'skanta-2026-10-12_23:32:34-rados-wip-bharath20-testing-20261012.132505-main-distro-default-trial/631307': 'cluster-log/health/discard-queue-overload',
    'skanta-2026-09-03_10:37:47-rados-wip-bharath10-testing-20260903.050751-main-distro-default-trial/534585': 'cluster-log/health/max-mds-above-mds-count',
    'skanta-2026-08-24_07:43:11-rados-wip-bharath7-testing-20260824.042435-main-distro-default-trial/508965': 'cluster-log/health/dead-ping-not-retried',
    'skanta-2026-07-02_01:10:52-rados-wip-bharath2-testing-2026-07-01-2021-distro-default-trial/335079': 'cluster-log/health/cephadm-failed-daemon-transient',
    'jenkins-build-2026-09-17_06:05:09-rados-main-distro-default-trial/563205': 'cluster-log/health/radosbench-populate-overfill',
    'jenkins-build-2026-09-17_06:05:09-rados-main-distro-default-trial/563307': 'cluster-log/health/radosbench-populate-overfill',
    'skanta-2026-06-04_09:53:35-rados-wip-bharath5-testing-2026-06-02-1032-distro-default-trial/263707': 'cluster-log/health/cephadm-refresh-failed-transient',
    'lflores-2026-04-17_22:03:40-rados-wip-lflores-testing-2-2026-04-08-1424-tentacle-distro-default-trial/159228': 'cluster-log/health/mon-restart-reconnect-delay',
    'yuriw-2026-01-22_22:41:44-rados-wip-yuri10-testing-2026-01-22-2036-tentacle-distro-default-trial/13615': 'cluster-log/health/mon-restart-reconnect-delay',
    'lflores-2026-01-23_19:07:45-rados-wip-rocky10-branch-of-the-day-2026-01-23-1769128778-distro-default-trial/15326': 'cluster-log/health/radosbench-populate-overfill',
    'yuriw-2026-01-23_21:16:01-rados-wip-yuri13-testing-2026-01-23-1852-reef-distro-default-trial/15685': 'cluster-log/health/cephadm-stray-daemon-transient',
    # Crimson osd.1 aborted on the pipeline's wrong-core assert at 04:20:38, ten seconds after
    # it booted; the new rbd pool's PGs it was primary of stayed creating+peering and mon.a
    # raised PG_AVAILABILITY at 04:21:37 (tracker 74203).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844697': 'cluster-log/health/crimson-pipeline-wrong-core',
    # Crimson osd.1 and osd.0 aborted on the same assert at about 05:51:14, while the ceph task
    # deep-scrubbed the PGs; mon.a kept failure reports of osd.0 pending and raised SLOW_OPS
    # ('mon.a has slow ops') at 05:52:19 (tracker 74203).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844929': 'cluster-log/health/crimson-pipeline-wrong-core',
}

LETTERS = 'abcdefghijklmnopqrstuvwxyz'

# The health checks the mon raises when an OSD has died: its PGs cannot peer or are
# degraded, or it is marked down. SLOW_OPS is taken too, but only as MON_SLOW_OPS says.
DEAD_OSD_CHECKS = ('PG_AVAILABILITY', 'PG_DEGRADED', 'OSD_DOWN', 'OSD_HOST_DOWN',
                   'OSD_ROOT_DOWN')
# The daemon watchdog's report of a daemon that died by itself, with how long since it first
# saw it so: ~0s the first time.
WATCHDOG_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~(\d+)s'
OSD_NAME = r'^([\w-]+)\.osd\.(\d+)$'
# The mon's slow op for an OSD's failure report, as it logs it to stderr.
MON_FAILURE = r'oldest is osd_failure\(failed \w+ osd\.(\d+) '
# SLOW_OPS is a dead OSD's check only where the slow ops are a mon's own ('mon.a has slow
# ops') and the mon logged them as failure reports of an OSD (MON_FAILURE): it held the dead
# OSD's reports without marking it down. An OSD's own slow ops ('osd.N has slow ops') have
# other causes, and are not taken.
MON_SLOW_OPS = r'\bmon\.\w+ has slow ops'
# The host a command ran on, as teuthology logs the command.
RUN_ON = r'teuthology\.orchestra\.run\.([\w.-]+):> '
# A crimson OSD's abort on its pipeline stage's core (tracker 74203), as only its own log has
# it: the function's line, with the op and the stage it entered, and the assert's expression
# on it or on one of the next lines; then the crash handler's 'Aborting Got SIGABRT'.
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
ASSERTION = "Assertion `stage.core == seastar::this_shard_id()' failed"
OP_OF = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'
ABORTED = (r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \[shard \d+:\w+\] osd - '
           r'Aborting Got SIGABRT on shard \d+')
# When a crimson OSD logged a line, and when the cluster log's line of the failure reason was
# logged (teuthology.log has it only at the teardown scan).
OSD_TIME = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard \d+:'
LOGGED_AT = r'^"(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)'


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


def crimson_pipeline_wrong_core(ctx, check):
    """done if, in a crimson job, an OSD that died (by the watchdog's first report or the
    mon's failure report) had aborted in its own log on the pipeline's stage.core ==
    this_shard_id() assert in PipelineHandle::enter_maybe_sync at ConnectionPipeline::
    AwaitActive before the mon raised the health check the job failed on; None otherwise,
    such as when the abort came only after the warning. For SLOW_OPS, the slow ops must be
    the mon's failure reports of an OSD."""
    if 'crimson' not in ctx.job.description:
        return None
    pending = None
    if check == 'SLOW_OPS':
        if not re.search(MON_SLOW_OPS, ctx.facts.get('message', '')):
            return None
        held = ctx.search('teuthology.log', MON_FAILURE, 'oldest is osd_failure(failed',
                          max_hits=1)
        if not held:
            return None
        pending = held[0]
    elif check not in DEAD_OSD_CHECKS:
        return None
    raised = re.match(LOGGED_AT, ctx.job.reason.strip())
    if not raised:
        return None
    raised_at = f'{raised.group(1)} {raised.group(2)}'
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
        near = ctx.between(max(1, crashed.line - 20), crashed.line + 3, crashed.file)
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
        reporter = ctx.facts.get('reporter', '') or 'the mon'
        seen = (f'; the daemon watchdog reported osd.{osd} failed{at(reported)}'
                if 'daemon_watchdog' in reported.text else '')
        lines = [crashed]
        if asserted and asserted[0].line != crashed.line:
            lines.append(asserted[0])
        lines += aborted[:1] + [reported]
        if pending and pending != reported:
            lines.append(pending)
        lines += [warned] if warned else []
        if pending:
            failed = re.search(MON_FAILURE, pending.text).group(1)
            why = (f"The slow ops were {reporter}'s own: failure reports of osd.{failed}, which "
                   f'it held without marking that OSD down (it logged them{at(pending)}), and '
                   'the test does not ignore SLOW_OPS')
        else:
            why = (f'The mon raised {check} because osd.{osd} was gone, and the test does not '
                   'ignore it')
        facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                 'assert_function': 'PipelineHandle::enter_maybe_sync',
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
            f'{why}; a crimson OSD writes its crash only to its own log, so teuthology.log '
            f'does not show it{seen}',
            *lines,
            key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
            **facts,
        )
    return None


@node('cluster-log/health', 'What was behind the health check?')
def cluster_log_health(ctx):
    check = ctx.facts.get('check', '')
    reporter = ctx.facts.get('reporter', '')
    if check.endswith('DEVICE_DISCARD_QUEUE') and reporter.startswith('mon.'):
        slow = ctx.search(f'remote/*/log/ceph-{reporter}.log.gz',
                          r'(osd\.\d+) Slow discard on (\w+), queue: (\d+) items',
                          'Slow discard on', max_hits=1)
        if slow:
            found = re.search(r'(osd\.\d+) Slow discard on (\w+), queue: (\d+) items', slow[0].text)
            osd, device = found.group(1), found.group(2)
            return done('discard-queue-overload',
                        f'{osd} had an overloaded {device} discard queue ({found.group(3)} items), '
                        'which raised the health warning; the test does not ignore '
                        f'{check} in its log-ignorelist',
                        slow[0], key=f'{check}: discard queue overload',
                        osd=osd, device=device)
    if check == 'MDS_UP_LESS_THAN_MAX' and reporter.startswith('mon.'):
        setting = ctx.search('teuthology.log',
                             r'cephtool/test\.sh:\d+: test_mon_mds:\s+ceph fs set (\S+) max_mds (\d+)',
                             'test_mon_mds', max_hits=1)
        if setting:
            found = re.search(r'ceph fs set (\S+) max_mds (\d+)', setting[0].text)
            fs, max_mds = found.group(1), found.group(2)
            return done('max-mds-above-mds-count',
                        f'the cephtool workunit (test_mon_mds) set max_mds to {max_mds} on '
                        f'filesystem {fs}{at(setting[0])} while the cluster has fewer MDS daemons, '
                        f'so {reporter} raised {check}, which is expected; the test does not '
                        'ignore it in its log-ignorelist',
                        setting[0], key=f'{check}: cephtool test_mon_mds raises max_mds',
                        fs=fs, max_mds=max_mds)
    if check == 'MON_NETSPLIT' and reporter.startswith('mon.'):
        split = ctx.search(f'remote/*/log/ceph-{reporter}.log.gz',
                           r'health Netsplit detected between mon\.(\w+) and mon\.(\w+), elapsed time',
                           'Netsplit detected between mon.', max_hits=1)
        if split:
            found = re.search(r'between mon\.(\w+) and mon\.(\w+), elapsed time', split[0].text)
            first, second = found.group(1), found.group(2)
            if len(first) == 1 and len(second) == 1 and second in LETTERS:
                rank = LETTERS.index(second)
                dead = ctx.search(f'remote/*/log/ceph-mon.{first}.log.gz',
                                  rf'report_dead_connection peer_rank: {rank} ',
                                  'report_dead_connection', max_hits=1)
                if dead:
                    return done('dead-ping-not-retried',
                                f'{reporter} logged {check} between mon.{first} and mon.{second}'
                                f'{at(split[0])}, although both mons were running: mon.{first} kept '
                                f'reporting mon.{second} as a dead connection{at(dead[0])}, because a '
                                'mon that has marked a peer dead does not ping it again after a '
                                'messenger reconnect (tracker 79814), and the test does not ignore '
                                f'{check} in its log-ignorelist',
                                split[0], dead[0],
                                key=f'{check}: mon ping to dead peer not retried after reconnect')
    if check == 'MON_NETSPLIT' and reporter.startswith('mon.'):
        restart = ctx.search('teuthology.log',
                             r'tasks\.ceph\.mon\.(\w+):Restarting daemon',
                             'Restarting daemon', max_hits=1)
        pairs = ctx.search(f'remote/*/log/ceph-{reporter}.log.gz',
                           r'"message": "Netsplit detected between mon\.(\w+) and mon\.(\w+)"',
                           'Netsplit detected between mon.', max_hits=50) if restart else []
        if pairs:
            found = re.search(r'between mon\.(\w+) and mon\.(\w+)"', pairs[-1].text)
            first, second = found.group(1), found.group(2)
            if len(first) == 1 and len(second) == 1 and first in LETTERS and second in LETTERS:
                one = ctx.search(f'remote/*/log/ceph-mon.{first}.log.gz',
                                 rf'elector\(\d+\) begin_dead_ping to peer {LETTERS.index(second)}\b',
                                 'begin_dead_ping to peer', max_hits=1)
                other = ctx.search(f'remote/*/log/ceph-mon.{second}.log.gz',
                                   rf'elector\(\d+\) begin_dead_ping to peer {LETTERS.index(first)}\b',
                                   'begin_dead_ping to peer', max_hits=1)
                if one and other:
                    return done('mon-restart-reconnect-delay',
                                f'{reporter} logged {check} between mon.{first} and mon.{second}'
                                f'{at(pairs[-1])} while the job was restarting mons{at(restart[0])}: '
                                f'both mons were running but began dead-pinging each other{at(one[0])}, '
                                'because the restarted mon was slow to reconnect after the restart '
                                '(tracker 71344), and the test does not ignore '
                                f'{check} in its log-ignorelist',
                                restart[0], pairs[-1], one[0], other[0],
                                key=f'{check}: slow mon reconnect after a mon restart',
                                first=first, second=second)
        elif restart:
            health_line = ctx.search('teuthology.log',
                                     r'Health check failed: \d+ network partitions? detected \(MON_NETSPLIT\)',
                                     'MON_NETSPLIT', max_hits=1)
            line = health_line[0] if health_line else restart[0]
            return done('mon-restart-reconnect-delay',
                        f'{reporter} logged {check}{at(line)} while the job was restarting mons'
                        f'{at(restart[0])}: the restarted mon was slow to reconnect after the '
                        'restart (tracker 71344), and the test does not ignore '
                        f'{check} in its log-ignorelist',
                        restart[0], line,
                        key=f'{check}: slow mon reconnect after a mon restart')
    if check == 'CEPHADM_FAILED_DAEMON' and reporter.startswith('mon.'):
        cleared = ctx.search('remote/*/log/*/ceph.log.gz',
                             r'Health check cleared: CEPHADM_FAILED_DAEMON',
                             'Health check cleared: CEPHADM_FAILED_DAEMON',
                             max_hits=1) or \
                  ctx.search('teuthology.log',
                             r'Health check cleared: CEPHADM_FAILED_DAEMON',
                             'Health check cleared: CEPHADM_FAILED_DAEMON',
                             max_hits=1)
        if cleared:
            return done('cephadm-failed-daemon-transient',
                        f'{reporter} logged [WRN] CEPHADM_FAILED_DAEMON, which cleared on the '
                        f'next cephadm refresh{at(cleared[0])}: a daemon was transiently in '
                        "unknown state during startup because cephadm ls maps 'unknown' to "
                        '.error (tracker 65728), causing a spurious health warning that the '
                        'teardown cluster-log scan caught',
                        cleared[0],
                        key='CEPHADM_FAILED_DAEMON: transient unknown state during startup')
    if check == 'CEPHADM_REFRESH_FAILED' and reporter.startswith('mon.'):
        cleared = ctx.search('remote/*/log/*/ceph.log.gz',
                             r'Health check cleared: CEPHADM_REFRESH_FAILED',
                             'Health check cleared: CEPHADM_REFRESH_FAILED',
                             max_hits=1)
        if cleared:
            return done('cephadm-refresh-failed-transient',
                        f'{reporter} logged [WRN] CEPHADM_REFRESH_FAILED, which cleared on the '
                        f'next cephadm refresh{at(cleared[0])}: cephadm could not probe a daemon '
                        'that was still starting up, raising a spurious health warning that the '
                        'teardown cluster-log scan caught (tracker 77415)',
                        cleared[0],
                        key='CEPHADM_REFRESH_FAILED: transient probe failure during daemon startup')
    if check == 'CEPHADM_STRAY_DAEMON' and reporter.startswith('mon.'):
        cleared = ctx.search('teuthology.log',
                             r'Health check cleared: CEPHADM_STRAY_DAEMON',
                             'Health check cleared: CEPHADM_STRAY_DAEMON',
                             max_hits=1)
        if cleared:
            return done('cephadm-stray-daemon-transient',
                        f'{reporter} logged [WRN] CEPHADM_STRAY_DAEMON, which cleared{at(cleared[0])}: '
                        'a daemon was transiently not managed by cephadm during a reconfiguration '
                        '(tracker 64872), causing a spurious health warning that the teardown '
                        'cluster-log scan caught',
                        cleared[0],
                        key='CEPHADM_STRAY_DAEMON: transient stray daemon during reconfiguration')
    # thrash-backfill-full fills OSDs on purpose, so a nearfull warning there is
    # not explained by the populate run alone.
    if check in ('OSD_NEARFULL', 'POOL_NEARFULL') and \
            'thrash-backfill-full' not in ctx.job.description:
        populate = ctx.search('teuthology.log',
                              r"rados .*--pool=(\S+) bench --concurrent-ios=\d+ 60 write --no-cleanup'",
                              'write --no-cleanup', max_hits=1)
        uncapped = ctx.search('teuthology.log',
                              r'Maintaining \d+ concurrent writes of 4194304 bytes to objects of '
                              r'size 4194304 for up to 60 seconds or 0 objects',
                              'for up to 60 seconds or 0 objects', max_hits=1)
        if populate and uncapped:
            pool = re.search(r'--pool=(\S+)', populate[0].text).group(1)
            made = ctx.search('teuthology.log', r'Total writes made:\s+(\d+)',
                              'Total writes made:', max_hits=1)
            writes = re.search(r'Total writes made:\s+(\d+)', made[0].text).group(1) if made else ''
            return done('radosbench-populate-overfill',
                        f'the radosbench task populated pool {pool} for its read run'
                        f'{at(populate[0])} with an uncapped 60-second write of default 4 MB '
                        'objects, ignoring its objectsize'
                        f'{f" ({writes} writes)" if writes else ""}, which filled an OSD past '
                        f'the nearfull ratio, so {reporter or "the mon"} raised {check}; the test '
                        'does not ignore it in its log-ignorelist',
                        populate[0], uncapped[0],
                        key='nearfull: radosbench populate run writes uncapped 4 MB objects',
                        pool=pool)
        cbt = ctx.search('teuthology.log',
                         r'-p (\S+) bench -b \d+ \d+ write --concurrent-ios \d+ .*--no-cleanup',
                         'write --concurrent-ios', max_hits=1)
        if cbt:
            pool = re.search(r'-p (\S+) bench', cbt[0].text).group(1)
            usage = ctx.search('teuthology.log',
                               rf"Pool '{re.escape(pool)}' root_id -?\d+ using (0\.[89]\d*) of space",
                               'of space', max_hits=1)
            if usage:
                used = re.search(r'using (0\.[89]\d*) of space', usage[0].text).group(1)
                return done('radosbench-populate-overfill',
                            f'the cbt task ran rados bench write on pool {pool}{at(cbt[0])} '
                            f'with --no-cleanup for 60 s, which left the pool using {used[:4]} of '
                            f'the cluster space{at(usage[0])}, so an OSD crossed the nearfull ratio '
                            f'and {reporter or "the mon"} raised {check}; the test does not ignore '
                            'it in its log-ignorelist (tracker 74518)',
                            cbt[0], usage[0],
                            key='nearfull: cbt radosbench write fills the pool',
                            pool=pool)
    # A crimson OSD that died on its pipeline stage's core assert before the mon raised the
    # check (tracker 74203): the check is only what its death left behind.
    found = crimson_pipeline_wrong_core(ctx, check)
    if found:
        return found
    return unknown('none of the causes this node knows')
# learned: 2026-10-30 bob-analyst, from yuriw-2026-01-22_22:41:44-rados-wip-yuri10-testing-2026-01-22-2036-tentacle-distro-default-trial/13615, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844697, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844929, as Claude Code for aainscow, as the reviewer said
