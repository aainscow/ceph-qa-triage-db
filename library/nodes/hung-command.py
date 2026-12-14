import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import CLUSTER_LOGS, at, daemon_logs, frame_name, short, stack_facts

EXAMPLES = {
    'skanta-2026-11-02_04:43:35-rados-wip-bharath18-testing-20261029.065635-main-distro-default-trial/701987': 'hung/command/dispatch-delay-queued-for-pg',
    'skanta-2026-07-12_04:39:06-rados-wip-bharath12-testing-2026-07-09-1411-distro-default-trial/356703': 'hung/command/ceph-daemon-config-set-hang',
    'yuriw-2026-10-21_19:23:54-rados-wip-yuri14-testing-20261021.151926-tentacle-distro-default-trial/664526': 'hung/command/cephadm-rm-cluster',
    'yuriw-2026-10-21_19:23:54-rados-wip-yuri14-testing-20261021.151926-tentacle-distro-default-trial/664996': 'hung/command/thrasher-min-size-pgs-not-active',
    'skanta-2026-09-25_03:59:04-rados-wip-bharath29-testing-20260924.231744-main-distro-default-trial/581671': 'hung/command/dispatch-delay-queued-for-pg',
    'skanta-2026-09-12_14:24:38-rados-wip-bharath12-testing-20260911.231931-main-distro-default-trial/553732': 'hung/command/objectstore-synthetic-csum-hang',
    'skanta-2026-08-25_00:08:14-rados-wip-bharath11-testing-20260824.222329-main-distro-default-trial/510700': 'hung/command/osd-down-never-returned',
    'skanta-2026-07-19_00:55:49-rados-wip-bharath5-testing-2026-07-19-0500-distro-default-trial/376260': 'hung/command/ceph-daemon-config-set-hang',
    'jayaprakash-2026-07-15_18:38:17-rados-wip-jaya-bs-testing2-15-07-2026-distro-default-trial/366546': 'hung/command/host-drain-osd-not-scheduled',
    'skanta-2026-04-13_14:09:46-rados-wip-bharath11-testing-2026-04-13-1517-distro-default-trial/148457': 'hung/command/dispatch-delay-queued-for-pg',
    'jayaprakash-2026-03-06_10:20:34-rados-wip-jaya-bs-testing-06-03-2025-distro-default-trial/90431': 'hung/command/workunit-clone-git-ceph-com-504',
    'nmordech-2026-03-17_06:34:53-upgrade-wip-rocky10-branch-of-the-day-2026-03-16-1773712510-distro-default-trial/104134': 'hung/command/osd-start-limit-hit',
    'pdonnell-2026-05-27_21:13:45-upgrade-wip-pdonnell-testing-20260527.030902-main-distro-default-trial/243486': 'hung/command/osd-start-limit-hit',
    'pdonnell-2026-05-27_21:13:45-upgrade-wip-pdonnell-testing-20260527.030902-main-distro-default-trial/243543': 'hung/command/osd-start-limit-hit',
    'pdonnell-2026-05-27_21:13:45-upgrade-wip-pdonnell-testing-20260527.030902-main-distro-default-trial/243569': 'hung/command/osd-start-limit-hit',
    'pdonnell-2026-05-27_21:13:45-upgrade-wip-pdonnell-testing-20260527.030902-main-distro-default-trial/243742': 'hung/command/osd-start-limit-hit',
    'pdonnell-2026-05-27_21:13:45-upgrade-wip-pdonnell-testing-20260527.030902-main-distro-default-trial/243773': 'hung/command/osd-start-limit-hit',
    'pdonnell-2026-05-27_21:13:45-upgrade-wip-pdonnell-testing-20260527.030902-main-distro-default-trial/243805': 'hung/command/osd-start-limit-hit',
    'yuriw-2026-08-04_13:05:43-rados-wip-yuri8-testing-20260803.202233-umbrella-distro-default-trial/429256': 'hung/command/apt-update-stalled',
    'skanta-2026-10-28_03:26:26-rados-wip-bharath28-testing-20261027.075645-squid-distro-default-trial/685220': 'hung/command/osd-recovery-bench-waits-for-dead-osd',
    'skanta-2026-11-27_05:28:01-rados-wip-bharath4-testing-20261126.112938-main-distro-default-trial/799689': 'hung/command/osd-revive-systemd-spawn-failed',
    # The ceph task ran 'rbd pool init rbd' at 06:30:44, right after creating the rbd pool;
    # crimson osd.1 aborted on the pipeline's wrong-core assert at 06:30:45 and the mon marked
    # it down at 06:31:14. The watchdog was not running yet, so the job hung (tracker 74203).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845020': 'hung/command/crimson-pipeline-wrong-core',
    # ceph_test_rados (replica_split_reads_small_split, copy_from 50) on 16 crimson OSDs: its
    # first copy_from, op 1027, started at 08:32:45 and was still among the 64 ops it waited
    # on at 08:32:51; osd.13, the first OSD the mon reported with slow ops (08:33:18), logged
    # "Exceptional future ignored: std::runtime_error (op 'copy-from' not supported)" at
    # 08:32:45, and the job was killed at 14:28:55 (tracker 72512).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845268': 'hung/command/crimson-copy-from-not-supported',
    # rados/thrash-stretch with the stretch zone thrasher: print ran at 08:24:40 and teuthology
    # joined the rados task from then on; ceph_test_rados's first copy_from, op 56, started at
    # 08:25:18 and was among the 16 ops it last said it waited on, at 08:25:31, about 26,700
    # lines before the kill; osd.13 (SLOW_OPS on osd.11 and osd.13 at 08:25:54) logged the
    # copy-from exception at 08:25:19, and the last command, at 14:18:18, was the zone
    # thrasher's 'ceph osd dump' (tracker 72512).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845238': 'hung/command/crimson-copy-from-not-supported',
    # rados/singleton all/lost-unfound on three crimson OSDs: the task injected
    # --osd-min-pg-log-entries 100000000 into osd.1 at 05:28:10.607, stopped osd.0 and wrote
    # new_1 to pg 2.5 (acting [1]) at 05:28:11.639; osd.1 aborted at 05:28:12,631 on
    # std::clamp's "Assertion '!(__hi < __lo)' failed" in PG::get_target_pg_log_entries <-
    # PeeringState::calc_trim_to_aggressive; the watchdog reported it failed at 05:28:22 and
    # barked at 05:33:24, and the put waited until the kill at 11:23:09 (tracker 84436).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844873': 'hung/command/crimson-pg-log-entries-clamp',
    # rados/cephadm/osds rmdir-reactivate on crimson OSDs: "ceph cephadm osd activate trial022"
    # at 04:18:32 printed "Created osd(s) 1 on host 'trial022'" at 04:18:35, after cephadm had
    # deployed osd.1 again at 04:18:33; the redeployed osd.1 crashed on each of its five starts,
    # 04:18:35 to 04:19:22 (RECENT_CRASH), wrote nothing more to its own log, and the mon's
    # health detail had it in error state at 04:30:00 (CEPHADM_FAILED_DAEMON); the test's
    # "while ! ceph orch ps --daemon_type osd | grep osd.1 | grep running" loop ran until the
    # kill at 10:15:29. No tracker yet.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844696': 'hung/command/osd-activate-redeployed-osd-crashed',
    # rmdir-reactivate jobs where the activate redeployed nothing: it printed "Created no
    # osd(s) on host trial032; already created?" (397081; trial040 in 239072, trial058 in
    # 310541, trial036 in 263739), tracker 76979, which 78780 duplicates. This node does not
    # answer them, and record 78780 finds them by its confirm check.
    'yuriw-2026-07-24_14:18:54-rados-wip-yuri15-testing-20260723.210930-umbrella-distro-default-trial/397081': 'hung/command',
    'yuriw-2026-05-26_23:16:45-rados-wip-yuri10-testing-20260526.155424-main-distro-default-trial/239072': 'hung/command',
    'yuriw-2026-06-23_14:11:44-rados-wip-yuri11-testing-20260622.225138-umbrella-distro-default-trial/310541': 'hung/command',
    'skanta-2026-06-04_09:53:35-rados-wip-bharath5-testing-2026-06-02-1032-distro-default-trial/263739': 'hung/command',
}

# A crimson OSD that died on its pipeline stage's core assert (tracker 74203) while one of
# the ceph task's own commands waited on it. The ceph task starts the daemon watchdog only
# once it has set the cluster up, so nothing reported the dead OSD or barked, and the
# command waited until the max job timeout.
# The daemon watchdog's report of a daemon that died by itself.
WATCHDOG_FAILED = r'daemon_watchdog:daemon \S+ is failed for ~\d+s'
# The mon marking down an OSD its peers reported failed, in the cluster log.
OSD_MARKED_DOWN = r'cluster \[INF\] osd\.(\d+) failed \(root='
# The OSD's abort, as only its own log has it: glibc's assert line, "ceph-osd:
# ./src/crimson/common/operation.h:N: ... crimson::PipelineHandle::enter_maybe_sync(...)
# [with OpT = crimson::osd::RemotePeeringEvent; T = crimson::osd::ConnectionPipeline::
# AwaitActive; ...]: Assertion `stage.core == seastar::this_shard_id()' failed.", and, where
# the process lived to flush it, a few lines later the crash handler's "ERROR 2026-12-12
# 06:30:45,996 [shard 0:main] osd - Aborting Got SIGABRT on shard 0 - Stopping all shards".
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
ASSERTION = "Assertion `stage.core == seastar::this_shard_id()' failed"
OP_OF = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'
ABORTED = (r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \[shard \d+:\w+\] osd - '
           r'Aborting Got SIGABRT on shard \d+')
# When a crimson OSD logged a line, and when teuthology or the mon logged one.
OSD_TIME = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard \d+:'
LOG_TIME = r'^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)'
# How many lines after the assert the crash handler's abort may come, when other shards
# write in between.
FOLLOW = 10
# How many seconds later than the mon's mark-down the OSD's log may date its abort: the
# hosts stamp their lines by their own clocks.
SKEW = 5
# How many seconds after the hung command started the OSD must have died, for its death to
# be why the command hung, not something that happened while the job already hung.
WINDOW = 600


def stamp(pattern, hit):
    """When hit was logged, by pattern, as 'YYYY-MM-DD HH:MM:SS'; '' if it does not say."""
    found = re.search(pattern, hit.text) if hit else None
    return f'{found.group(1)} {found.group(2)}' if found else ''


def clock(time):
    """A stamp's seconds into its day."""
    hours, minutes, seconds = time[11:].split(':')
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def seconds_after(time, since):
    """How many seconds the stamp time is after the stamp since, of one job (a day apart at
    most); negative if it is before."""
    gap = clock(time) - clock(since)
    if time[:10] > since[:10]:
        gap += 86400
    elif time[:10] < since[:10]:
        gap -= 86400
    return gap


def crimson_pipeline_wrong_core(ctx):
    """done if, in a crimson job whose ceph task's own command hung and whose daemon
    watchdog reported nothing before the job was killed, the first OSD the mon marked down
    had aborted, in its own log, on the pipeline's stage.core == this_shard_id() assert in
    PipelineHandle::enter_maybe_sync at ConnectionPipeline::AwaitActive, no later than the
    mark-down and within WINDOW seconds of the hung command's start; None otherwise."""
    if 'crimson' not in ctx.job.description or ctx.facts.get('hung_task') != 'ceph':
        return None
    killed = ctx.last('killed')
    if not killed:
        return None
    ran = [h for h in ctx.hits('command') if h.line < killed.line]
    if not ran:
        return None
    cmd = ran[-1]
    started_at, killed_at = stamp(LOG_TIME, cmd), stamp(LOG_TIME, killed)
    if not started_at or not killed_at:
        return None
    watched = ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=1)
    if watched and watched[0].line < killed.line:
        return None
    marked = None
    for logs in CLUSTER_LOGS:
        found = ctx.search(logs, OSD_MARKED_DOWN, ' failed (root=', max_hits=1)
        if found:
            marked = found[0]
            break
    marked_at = stamp(LOG_TIME, marked)
    if not marked_at or seconds_after(marked_at, killed_at) >= 0:
        return None
    osd = re.search(OSD_MARKED_DOWN, marked.text).group(1)
    named = re.search(r'([\w-]+)\.log(?:\.gz)?$', marked.file)
    cluster = named.group(1) if named else 'ceph'
    for log in (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
                f'remote/*/log/*/{cluster}-osd.{osd}.log.gz'):
        function = ctx.search(log, PIPELINE_FUNCTION, 'PipelineHandle::enter_maybe_sync(',
                              max_hits=1)
        if not function:
            continue
        crashed = function[0]
        near = ctx.between(max(1, crashed.line - 20), crashed.line + FOLLOW, crashed.file)
        asserted = [h for h in near if crashed.line <= h.line <= crashed.line + 3
                    and re.search(PIPELINE_ASSERT, h.text)]
        aborted = [h for h in near if crashed.line < h.line <= crashed.line + FOLLOW
                   and re.search(ABORTED, h.text)]
        if not asserted and not aborted:
            return None
        if 'AwaitActive' not in crashed.text + ''.join(h.text for h in asserted[:1]):
            return None
        # When it aborted: the crash handler's line just after the assert, or else the last
        # line before the assert that says when it was logged.
        timed = [h for h in near if h.line < crashed.line and re.search(OSD_TIME, h.text)]
        shown = aborted[0] if aborted else (timed[-1] if timed else None)
        died_at = stamp(OSD_TIME, shown)
        if not died_at:
            return None
        if seconds_after(died_at, marked_at) > SKEW:
            return None
        after = seconds_after(died_at, started_at)
        if after > WINDOW:
            return None
        op = re.search(OP_OF, crashed.text)
        what = f'a {op.group(1)}' if op else 'an op'
        stage = op.group(2) if op else 'its pipeline stage'
        since = (f'{after} s after the command started' if after >= 0
                 else f'{-after} s before the command started')
        command = ctx.facts.get('command', '') or 'its last command'
        lines = [cmd, crashed]
        if asserted and asserted[0].line != crashed.line:
            lines.append(asserted[0])
        lines += aborted[:1] + [marked, killed]
        facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                 'assert_function': 'PipelineHandle::enter_maybe_sync',
                 'assertion': 'stage.core == seastar::this_shard_id()',
                 'source': 'crimson/common/operation.h', 'log': crashed.file}
        if op:
            facts['op'] = op.group(1)
            facts['stage'] = op.group(2)
        return done(
            'crimson-pipeline-wrong-core',
            f'the ceph task\'s command "{command}"{at(cmd)} never returned because a crimson '
            f'OSD died under it: osd.{osd}, the first OSD the mon marked down{at(marked)}, had '
            f'aborted in its own log at {died_at[11:]} ({since}) on "{ASSERTION}" in '
            'crimson::PipelineHandle::enter_maybe_sync (src/crimson/common/operation.h), '
            f"{what} entering {stage} on another shard than the stage's (tracker 74203). The "
            'daemon watchdog, which the ceph task starts only once its setup is done, reported '
            'nothing, so nothing stopped the job, and the command waited until the max job '
            f'timeout{at(killed)}. A crimson OSD writes its crash only to its own log, so '
            'teuthology.log does not show it',
            *lines,
            key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
            **facts,
        )
    return None


# ceph_test_rados ops that crimson OSDs never answered (tracker 72512). Crimson does not
# implement the copy-from op: OpsExecuter::do_execute_op threw std::runtime_error for it,
# which escaped the client request's error handling as an ignored exceptional future, so
# the OSD sent no reply and the op stayed in flight. The workload's max_in_flight slots fill
# with copy_froms that never finish, and it waits for them until the max job timeout. Only
# the OSDs' own logs show why.
# A copy_from the workload started, as ceph_test_rados prints it: "1027: copy_from oid 339
# from oid 424 current snap is 0".
COPY_FROM_STARTED = r'stdout:(\d+): copy_from oid \d+ from oid \d+'
# The ops it waits on, as it prints them while all its slots are taken: " waiting on 64 ops,
# inflight ops=(1027,1030,...)".
IN_FLIGHT = r'waiting on (\d+) ops, inflight ops=\(([\d,]+)\)'
# How many lines before the kill the workload's last list of the ops it waited on may be.
IN_FLIGHT_BACK = 400
# How many of the workload's lists of ops in flight are read at most, where its last is not
# among the lines just before the kill: where a thrasher kept running beside it (845238),
# hours of the thrasher's lines follow the workload's last. If the log has more, its last
# is not known, and the node does not answer.
IN_FLIGHT_MOST = 20000
# The mon's SLOW_OPS check in the cluster log, with the OSDs that have slow ops.
SLOW_OPS = (r'cluster \[WRN\] Health check (?:failed|update): \d+ slow ops, oldest one '
            r'blocked for \d+ sec, (?:daemons \[([^\]]+)\] have|(osd\.\d+) has) slow ops')
# How many of the check's first lines are read, and the own logs of how many of the OSDs
# they name.
SLOW_LINES = 5
SLOW_OSDS = 4
# The crimson OSD's own log, where the exception escaped; its backtrace follows on the line.
COPY_FROM_DROPPED = (r"Exceptional future ignored: std::runtime_error "
                     r"\(op 'copy-from' not supported\)")
# The command line that started the workload.
TEST_RADOS_RAN = r'DEBUG:teuthology\.orchestra\.run\.[\w-]+:> .*\bceph_test_rados --'


def crimson_copy_from_not_supported(ctx):
    """done if, in a crimson job whose rados task hung in ceph_test_rados (the last command
    it ran, or the task teuthology was joining when the job was killed, while another task
    ran commands), the first copy_from the workload started was still among the ops it last
    said it waited on before the kill, and the own log of one of the first OSDs the mon
    reported with slow ops has crimson's ignored exception for the copy-from op it does not
    support; None otherwise."""
    if 'crimson' not in ctx.job.description:
        return None
    killed = ctx.last('killed')
    if not killed:
        return None
    command = ctx.facts.get('command', '')
    in_rados = ctx.facts.get('hung_task') == 'rados' and command.startswith('ceph_test_rados')
    # The rados task only starts ceph_test_rados and yields: the tasks after it run at once,
    # and teuthology then unwinds the rados task and waits for the workload, while a task
    # started before it (a thrasher) keeps running commands. The last task it unwound
    # before the kill then says it was waiting for the workload.
    unwound = [h for h in ctx.hits('unwind') if h.line < killed.line]
    joining = None
    if unwound and ctx.match('unwind', unwound[-1]).group(1) == 'rados':
        joining = unwound[-1]
    if not in_rados and not joining:
        return None
    test_ran = []
    if not in_rados:
        test_ran = [h for h in ctx.search('teuthology.log', TEST_RADOS_RAN, 'ceph_test_rados --',
                                          max_hits=1) if h.line < killed.line]
        if not test_ran:
            return None
    started = ctx.search('teuthology.log', COPY_FROM_STARTED, ': copy_from oid ', max_hits=1)
    if not started or started[0].line > killed.line:
        return None
    first = re.search(COPY_FROM_STARTED, started[0].text).group(1)
    waiting = [h for h in ctx.between(max(1, killed.line - IN_FLIGHT_BACK), killed.line - 1)
               if re.search(IN_FLIGHT, h.text)]
    if not waiting:
        listed = ctx.search('teuthology.log', IN_FLIGHT, 'inflight ops=(',
                            max_hits=IN_FLIGHT_MOST)
        if len(listed) >= IN_FLIGHT_MOST:
            return None
        waiting = [h for h in listed if started[0].line < h.line < killed.line]
    if not waiting:
        return None
    count, ops = re.search(IN_FLIGHT, waiting[-1].text).groups()
    if first not in ops.split(','):
        return None
    slow = []
    for logs in CLUSTER_LOGS:
        slow = ctx.search(logs, SLOW_OPS, 'slow ops, oldest one blocked for',
                          max_hits=SLOW_LINES)
        if slow:
            break
    osds = []
    for hit in slow:
        for osd in re.findall(r'\bosd\.\d+\b', hit.text):
            if osd not in osds:
                osds.append(osd)
    ran = [h for h in ctx.hits('command') if h.line < killed.line]
    for who in osds[:SLOW_OSDS]:
        dropped = []
        for log in daemon_logs(who):
            dropped = ctx.search(log, COPY_FROM_DROPPED, "op 'copy-from' not supported",
                                 max_hits=1)
            if dropped:
                break
        if not dropped:
            continue
        reported = [h for h in slow if re.search(re.escape(who) + r'\b', h.text)][0]
        dropped_at = stamp(OSD_TIME, dropped[0])
        logged = f' at {dropped_at[11:]}' if dropped_at else ''
        if in_rados:
            lines = ran[-1:]
            waited = ('so the ops stayed in flight and the workload waited for them until the '
                      f'max job timeout{at(killed)}')
        else:
            lines = test_ran[:1] + [joining] + ran[-1:]
            last = (f'; the last command the job ran, "{command}"{at(ran[-1])}, was not the '
                    'workload\'s but that of a task still running beside it') if ran and command \
                else ''
            waited = ('so the ops stayed in flight, and teuthology, which had been joining the '
                      f'rados task since{at(joining)} to wait for ceph_test_rados to end, waited '
                      f'until the max job timeout{at(killed)}{last}')
        lines += [started[0], waiting[-1], reported, dropped[0], killed]
        return done(
            'crimson-copy-from-not-supported',
            f'ceph_test_rados hung because crimson OSDs never answered its copy_from ops: the '
            f'first copy_from it started (op {first}){at(started[0])} was still among the '
            f'{count} ops it last said it waited on{at(waiting[-1])}, and {who}, which the mon '
            f'reported with slow ops{at(reported)}, had logged{logged} in its own log '
            "\"Exceptional future ignored: std::runtime_error (op 'copy-from' not supported)\": "
            'crimson does not implement copy-from, and the exception escaped the request '
            f'without a reply (tracker 72512), {waited}. teuthology.log does not show the '
            "exception: only the OSDs' own logs do",
            *lines,
            key='ceph_test_rados hung: crimson OSD dropped copy-from, op not supported',
            daemon=who, daemon_type='osd', op='copy-from', log=dropped[0].file,
            exception="std::runtime_error (op 'copy-from' not supported)",
            in_flight=count,
        )
    return None


# A crimson OSD that aborted on libstdc++'s check of std::clamp's bounds (lo <= hi), called
# by crimson::osd::PG::get_target_pg_log_entries, which passes osd_min_pg_log_entries and
# osd_max_pg_log_entries as the bounds (tracker 84436). The lost_unfound tasks inject an
# osd_min_pg_log_entries far above the default max, and the OSD aborts on its next write as
# primary, so the test's write waits forever on the dead OSD. Only the OSD's own log has the
# assert, often split over two lines by another shard's output: "/usr/include/c++/14/bits/
# stl_algo.h:3626: constexpr const _Tp& std::clamp(const _Tp&, const _Tp&, const _Tp&) [with
# _Tp = unsign" + "ed int]: Assertion '!(__hi < __lo)' failed."; then "ERROR ... [shard 1:main]
# osd - Aborting Got SIGABRT on shard 1 - Stopping all shards", and about 200 lines later the
# backtrace, " 4# crimson::osd::PG::get_target_pg_log_entries() const in ceph-osd" and
# " 5# PeeringState::calc_trim_to_aggressive() in ceph-osd".
CLAMP_CALL = r'stl_algo\.h:\d+: .*\bstd::clamp\('
CLAMP_ASSERT = r"Assertion '!\(__hi < __lo\)' failed"
CLAMP_ASSERTION = "Assertion '!(__hi < __lo)' failed"
# How many lines after the std::clamp line the assertion's own words may be.
CLAMP_NEAR = 3
# The backtrace's frame of the function that called std::clamp, and any frame's function.
PG_LOG_FRAME = r'^\s*\d+# crimson::osd::PG::get_target_pg_log_entries\(\)'
BACKTRACE_FRAME = r'^\s*\d+# (.+) in \S+\s*$'
# How many lines after the assert the backtrace may start: the OSD stops its shards first.
BACKTRACE_AFTER = 2000
# The daemon watchdog's report of an OSD that died by itself, with its cluster.
WATCHDOG_OSD_FAILED = r'daemon_watchdog:daemon ([\w-]+)\.(osd\.\d+) is failed for ~\d+s'
# The test setting osd_min_pg_log_entries on an OSD: "ceph --cluster ceph tell osd.1
# injectargs '--osd-recovery-delay-start 1000 --osd-min-pg-log-entries 100000000'".
MIN_PG_LOG = (r'tell (osd\.\d+|osd\.\*) injectargs .*--osd[-_]min[-_]pg[-_]log[-_]entries'
              r'[ =](\d+)')
# The daemon watchdog killing every daemon.
BARKED = r'daemon_watchdog:BARK!'


def crimson_pg_log_entries_clamp(ctx):
    """done if, in a crimson job whose command hung, the first OSD the daemon watchdog
    reported failed before the kill (or, if it reported none, the first the mon marked down)
    had aborted, in its own log, on std::clamp's "!(__hi < __lo)" assert, with
    crimson::osd::PG::get_target_pg_log_entries in the backtrace after it, no later than that
    report and within WINDOW seconds of the hung command's start; None otherwise."""
    if 'crimson' not in ctx.job.description:
        return None
    killed = ctx.last('killed')
    if not killed:
        return None
    ran = [h for h in ctx.hits('command') if h.line < killed.line]
    if not ran:
        return None
    cmd = ran[-1]
    started_at, killed_at = stamp(LOG_TIME, cmd), stamp(LOG_TIME, killed)
    if not started_at or not killed_at:
        return None
    # The OSD that died: the first the daemon watchdog reported failed, or else the first
    # the mon marked down.
    dead = None
    watched = ctx.search('teuthology.log', WATCHDOG_OSD_FAILED, 'is failed for ~', max_hits=1)
    if watched and watched[0].line < killed.line:
        cluster, osd = re.search(WATCHDOG_OSD_FAILED, watched[0].text).groups()
        dead = (osd, cluster, watched[0], 'the daemon watchdog reported failed')
    else:
        for logs in CLUSTER_LOGS:
            found = ctx.search(logs, OSD_MARKED_DOWN, ' failed (root=', max_hits=1)
            if not found:
                continue
            marked_at = stamp(LOG_TIME, found[0])
            if marked_at and seconds_after(marked_at, killed_at) < 0:
                named = re.search(r'([\w-]+)\.log(?:\.gz)?$', found[0].file)
                dead = ('osd.' + re.search(OSD_MARKED_DOWN, found[0].text).group(1),
                        named.group(1) if named else 'ceph', found[0], 'the mon marked down')
            break
    if not dead:
        return None
    osd, cluster, reporter, how = dead
    reported_at = stamp(LOG_TIME, reporter)
    if not reported_at:
        return None
    number = osd.split('.')[1]
    for log in (f'remote/*/log/{cluster}-osd.{number}.log.gz',
                f'remote/*/log/*/{cluster}-osd.{number}.log.gz'):
        called = ctx.search(log, CLAMP_CALL, 'std::clamp(', max_hits=1)
        if not called:
            continue
        clamped = called[0]
        near = ctx.between(max(1, clamped.line - 20), clamped.line + BACKTRACE_AFTER,
                           clamped.file)
        asserted = [h for h in near if clamped.line <= h.line <= clamped.line + CLAMP_NEAR
                    and re.search(CLAMP_ASSERT, h.text)]
        if not asserted:
            return None
        aborted = [h for h in near if clamped.line < h.line <= clamped.line + FOLLOW
                   and re.search(ABORTED, h.text)]
        framed = [h for h in near if h.line > clamped.line and re.search(PG_LOG_FRAME, h.text)]
        if not framed:
            return None
        frame = framed[0]
        # The frame of get_target_pg_log_entries and the one after it, its caller: the only
        # two that a crimson backtrace without debug info names reliably.
        stacked = [h for h in near if frame.line <= h.line <= frame.line + 1
                   and re.search(BACKTRACE_FRAME, h.text)]
        functions = [re.search(BACKTRACE_FRAME, h.text).group(1) for h in stacked]
        # When it aborted: the crash handler's line just after the assert, or else the last
        # line up to the assert that says when it was logged.
        timed = [h for h in near if h.line <= clamped.line and re.search(OSD_TIME, h.text)]
        shown = aborted[0] if aborted else (timed[-1] if timed else None)
        died_at = stamp(OSD_TIME, shown)
        if not died_at:
            return None
        if seconds_after(died_at, reported_at) > SKEW:
            return None
        after = seconds_after(died_at, started_at)
        if after > WINDOW:
            return None
        injected = [h for h in ctx.search('teuthology.log', MIN_PG_LOG, 'min-pg-log-entries',
                                          'min_pg_log_entries', max_hits=10)
                    if h.line < killed.line
                    and re.search(MIN_PG_LOG, h.text).group(1) in (osd, 'osd.*')]
        barked = [h for h in ctx.search('teuthology.log', BARKED, 'BARK!', max_hits=1)
                  if h.line < killed.line]
        task = ctx.facts.get('hung_task', '')
        command = ctx.facts.get('command', '') or 'its last command'
        whose = f"the {task} task's command" if task else 'the command'
        since = (f'{after} s after the command started' if after >= 0
                 else f'{-after} s before the command started')
        names = [frame_name(f) for f in functions]
        chain = ' <- '.join(n for n in names if n) or 'crimson::osd::PG::get_target_pg_log_entries'
        why = ''
        facts = {'daemon': osd, 'daemon_type': 'osd', 'cluster': cluster, 'log': clamped.file,
                 'assert_function': 'std::clamp', 'assertion': '!(__hi < __lo)',
                 'source': 'bits/stl_algo.h'}
        facts.update(stack_facts(functions, 'std::clamp'))
        if injected:
            value = re.search(MIN_PG_LOG, injected[-1].text).group(2)
            facts['min_pg_log_entries'] = value
            why = (f'. The test had injected osd_min_pg_log_entries {value} into {osd}'
                   f'{at(injected[-1])}; get_target_pg_log_entries passes '
                   'osd_min_pg_log_entries and osd_max_pg_log_entries to std::clamp as its '
                   'bounds, and the assert says the min was above the max')
        then = (f'. The daemon watchdog barked and killed every daemon{at(barked[0])}, but the '
                'command has no timeout and kept waiting' if barked else '')
        lines = [cmd] + injected[-1:] + [clamped]
        if asserted[0].line != clamped.line:
            lines.append(asserted[0])
        lines += aborted[:1] + stacked + [reporter] + barked[:1] + [killed]
        return done(
            'crimson-pg-log-entries-clamp',
            f'{whose} "{command}"{at(cmd)} never returned because the crimson OSD it waited on '
            f'died: {osd}, which {how}{at(reporter)}, had aborted in its own log at '
            f'{died_at[11:]} ({since}) on libstdc++\'s "{CLAMP_ASSERTION}" in std::clamp, '
            f'called from {chain} (tracker 84436){why}{then}, until the max job timeout'
            f'{at(killed)}. A crimson OSD writes its crash only to its own log, so '
            'teuthology.log does not show it',
            *lines,
            key='crimson OSD abort: std::clamp !(__hi < __lo) in PG::get_target_pg_log_entries',
            **facts,
        )
    return None


# rados/cephadm/osds 2-ops/rmdir-reactivate stops an OSD, removes its daemon with "ceph orch
# daemon rm $OSD --force", re-adds its key, runs "ceph cephadm osd activate $HOST", and then
# waits in "while ! ceph orch ps --daemon_type osd | grep $OSD | grep running ; do sleep 5 ;
# done", which has no exit condition. Where the activate redeploys the OSD ("Created osd(s) 1
# on host 'trial022'") but the redeployed daemon crashes on every start, cephadm puts it in
# error state, and the wait runs until the max job timeout. Seen with crimson OSDs (cephadm
# osd_type: crimson): the redeployed osd.1 crashed about a second into each of five starts,
# 12 s apart, and wrote nothing to its own log; only the mon's health detail in the cluster
# log (RECENT_CRASH, CEPHADM_FAILED_DAEMON) says so, and the job was killed before teardown
# could gather the crash reports. Where the activate prints "Created no osd(s) on host X;
# already created?" instead, it redeployed nothing (tracker 76979, which 78780 duplicates):
# this does not answer those, and record 78780 finds them.
REACTIVATED = r'stderr:\+ ceph cephadm osd activate (\S+)\s*$'
REDEPLOYED = r"stdout:Created osd\(s\) ([\d,]+) on host '([^']+)'"
# The wait, as set -x prints it each time round: "+ grep osd.1".
WAIT_FOR = r'stderr:\+ grep (osd\.\d+)\s*$'
# How many lines before the kill the wait's last grep may be.
WAIT_BACK = 400
# How many of the health detail's lines are read for the OSD's error state and its crashes:
# the mon repeats the same lines every 10 minutes.
DETAIL_LINES = 40
# The job's config deploying crimson OSDs.
CRIMSON_OSDS = r'\bosd_type: crimson\b'


def osd_activate_redeployed_osd_crashed(ctx):
    """done if, in a cephadm.shell task killed while it still waited for an OSD to run,
    "ceph cephadm osd activate HOST" had redeployed that OSD ("Created osd(s) N on host
    'HOST'"), and the cluster log's health detail, logged after the activate and before the
    kill, says the OSD was in error state on HOST and had crashed there after the activate;
    None otherwise."""
    if ctx.facts.get('hung_task') != 'cephadm.shell':
        return None
    killed = ctx.last('killed')
    killed_at = stamp(LOG_TIME, killed)
    if not killed_at:
        return None
    activated = [h for h in ctx.search('teuthology.log', REACTIVATED,
                                       '+ ceph cephadm osd activate', max_hits=5)
                 if h.line < killed.line]
    if not activated:
        return None
    activate = activated[-1]
    activated_at = stamp(LOG_TIME, activate)
    host = re.search(REACTIVATED, activate.text).group(1)
    created = [h for h in ctx.search('teuthology.log', REDEPLOYED, 'Created osd(s) ',
                                     max_hits=5)
               if activate.line < h.line < killed.line
               and re.search(REDEPLOYED, h.text).group(2) == host]
    if not created or not activated_at:
        return None
    ids = re.search(REDEPLOYED, created[0].text).group(1).split(',')
    waiting = [h for h in ctx.between(max(1, killed.line - WAIT_BACK), killed.line - 1)
               if re.search(WAIT_FOR, h.text)]
    if not waiting or waiting[-1].line < created[0].line:
        return None
    who = re.search(WAIT_FOR, waiting[-1].text).group(1)
    if who.split('.')[1] not in ids:
        return None
    in_error = (r'cluster \[WRN\]\s+daemon ' + re.escape(who) + ' on ' + re.escape(host) +
                r' is in error state')
    crashed = (r'cluster \[WRN\]\s+' + re.escape(who) + ' crashed on host ' +
               re.escape(host) + r' at (\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)')
    for logs in CLUSTER_LOGS:
        errored = []
        for hit in ctx.search(logs, in_error, ' is in error state', max_hits=DETAIL_LINES):
            logged = stamp(LOG_TIME, hit)
            if logged and seconds_after(logged, activated_at) >= 0 \
                    and seconds_after(logged, killed_at) < 0:
                errored.append(hit)
        if not errored:
            continue
        # The crashes the health detail lists, each once, that came after the activate.
        crashes = {}
        for hit in ctx.search(errored[0].file, crashed, ' crashed on host ',
                              max_hits=DETAIL_LINES):
            logged, time = stamp(LOG_TIME, hit), stamp(crashed, hit)
            if not logged or not time or time in crashes:
                continue
            if seconds_after(logged, killed_at) < 0 and \
                    seconds_after(time, activated_at) >= -SKEW:
                crashes[time] = hit
        if not crashes:
            return None
        times = sorted(crashes)
        first = crashes[times[0]]
        if len(times) > 1:
            count = f'{len(times)} times, from {times[0][11:]} to {times[-1][11:]}'
        else:
            count = f'once, at {times[0][11:]}'
        printed = created[0].text.split('stdout:', 1)[1].strip()
        crimson = ctx.search('teuthology.log', CRIMSON_OSDS, 'osd_type: crimson', max_hits=1)
        kind = 'crimson ' if crimson else ''
        why = '; the job deploys crimson OSDs (cephadm osd_type: crimson)' if crimson else ''
        return done(
            'osd-activate-redeployed-osd-crashed',
            f'the test waited for {who} to run again after "ceph cephadm osd activate {host}"'
            f'{at(activate)}, which redeployed it ("{printed}"{at(created[0])}), but the '
            f'redeployed {kind}{who} crashed on start {count}, as the mon\'s health detail says'
            f'{at(first)}, and cephadm put it in error state ("daemon {who} on {host} is in '
            f'error state"{at(errored[0])}); the test\'s "while ! ceph orch ps --daemon_type '
            f'osd | grep {who} | grep running" loop has no exit condition, so it still ran'
            f'{at(waiting[-1])} when the job hit the max job timeout{at(killed)}{why}. Unlike '
            'tracker 76979, the activate did create the OSD',
            activate, created[0], first, errored[0], waiting[-1], killed, *crimson[:1],
            key='rmdir-reactivate: OSD redeployed by cephadm osd activate crashed on every '
                'start, daemon in error state' + (' (crimson OSDs)' if crimson else ''),
            daemon=who, daemon_type='osd', host=host, crashes=str(len(times)),
            **({'osd_type': 'crimson'} if crimson else {}))
    return None


@node('hung/command', 'Why did the command hang?')
def hung_command(ctx):
    command = ctx.facts.get('command', '')
    if command.startswith('cephadm rm-cluster'):
        cmd = ctx.last('command')
        return done('cephadm-rm-cluster',
                    f'cephadm rm-cluster hung during teardown{at(cmd)}',
                    cmd, key='cephadm rm-cluster hung')
    frame = ctx.search('teuthology.log', r'in test_pool_min_size$', 'in test_pool_min_size')
    waited = ctx.search('teuthology.log',
                        r"MaxWhileTries: 'check for active or peered' reached maximum tries",
                        "'check for active or peered'")
    if frame and waited:
        return done('thrasher-min-size-pgs-not-active',
                    f'the OSDThrasher failed in test_pool_min_size{at(waited[0])}: PGs were not '
                    'active or peered after killing OSDs, so the watchdog killed all daemons '
                    'and the job then hung until the max job timeout',
                    frame[0], waited[0],
                    key='OSDThrasher test_pool_min_size: PGs not active or peered',
                    thrasher_failure='test_pool_min_size')
    hung_task = ctx.facts.get('hung_task', '')
    if hung_task == 'kernel':
        updates = {}
        for hit in ctx.search('teuthology.log',
                              r'orchestra\.run\.([\w-]+):> sudo apt-get update',
                              'apt-get update', max_hits=20):
            updates.setdefault(re.search(r'run\.([\w-]+):>', hit.text).group(1), hit)
        enabled = {re.search(r'run\.([\w-]+):>', hit.text).group(1)
                   for hit in ctx.search('teuthology.log',
                                         r'orchestra\.run\.([\w-]+):> echo ttyS1 \| sudo tee',
                                         'kgdboc', max_hits=20)}
        rebooted = {re.search(r'on ([\w-]+)$', hit.text.strip()).group(1)
                    for hit in ctx.search('teuthology.log',
                                          r'Triggering safe hard reboot via SysRq on ([\w-]+)$',
                                          'Triggering safe hard reboot', max_hits=20)}
        for host, update in updates.items():
            if host in enabled or host in rebooted:
                continue
            stuck = ctx.search('teuthology.log',
                               r'orchestra\.run\.' + re.escape(host) + r'\.stdout:Ign:\d+ https?://',
                               'Ign:', max_hits=1)
            stuck = stuck or ctx.search('teuthology.log',
                                        r'orchestra\.run\.' + re.escape(host) +
                                        r'\.std\w+:\s+Connection failed',
                                        'Connection failed', max_hits=1)
            if stuck:
                return done('apt-update-stalled',
                            f'the kernel task hung because apt-get update on {host}{at(update)} '
                            f'never finished: the Ubuntu archive did not answer{at(stuck[0])}, '
                            f'so {host} never installed a kernel, rebooted or enabled kdb, '
                            'while the other hosts did, and the task waited for it until the '
                            'max job timeout',
                            update, stuck[0], ctx.last('killed'),
                            key='kernel task: apt-get update stalled on the Ubuntu archive',
                            stalled_host=host)
    if hung_task in ('rados', 'print') and re.search(r'dump_(?:ops_in_flight|blocked_ops|historic_ops)', command):
        delay = ctx.search('teuthology.log',
                           r'dispatch[ _]delay[ _]probability: 0?\.0*[1-9]',
                           'dispatch delay probability', 'dispatch_delay_probability')
        queued = ctx.search('teuthology.log',
                            r'"flag_point":\s*"queued for pg"',
                            'queued for pg')
        if delay and queued:
            return done('dispatch-delay-queued-for-pg',
                        f'the rados task hung: client ops stuck "queued for pg"{at(queued[0])} '
                        f'because osd-dispatch-delay (probability {delay[0].text.split()[-1]}) '
                        'starved the op queue under morepggrow peering churn',
                        delay[0], queued[0],
                        key='rados hung: dispatch-delay ops queued for pg')
    if hung_task == 'rados' and command.startswith('ceph osd dump'):
        waiting = ctx.search('teuthology.log', r'ceph_manager\.ceph:waiting for all up',
                             'waiting for all up', max_hits=1)
        if waiting:
            marked = ctx.search('remote/*/log/ceph.log.gz',
                                r'cluster \[INF\] Marking osd\.\d+ out \(has been down for \d+ seconds\)',
                                'Marking osd.', max_hits=200)
            failed = ctx.search('remote/*/log/ceph.log.gz',
                                r'cluster \[INF\] osd\.\d+ failed \(root=',
                                ' failed (root=', max_hits=200)
            for out in marked:
                found = re.search(r'Marking (osd\.\d+) out', out.text)
                if not found:
                    continue
                who = found.group(1)
                for down in failed:
                    if down.file != out.file or f'cluster [INF] {who} failed' not in down.text:
                        continue
                    boots = ctx.search(down.file,
                                       r'cluster \[INF\] ' + re.escape(who) + r' \S+ boot',
                                       ' boot', max_hits=200)
                    if any(boot.line > down.line for boot in boots):
                        continue
                    return done('osd-down-never-returned',
                                f'{who} was marked down{at(down)} and never came back up, so '
                                f'the wait for all OSDs up{at(waiting[0])} polled ceph osd dump '
                                'until the max job timeout',
                                down, out, waiting[0],
                                key='thrashosds: waiting for all up, OSD marked down and never returned',
                                osd=who)
    if hung_task == 'exec' and command.startswith('mkdir $TESTDIR/archive/ostest'):
        started = ctx.search('teuthology.log',
                             r'\[ RUN      \] \S*SyntheticMatrixCsumAlgorithm',
                             'SyntheticMatrixCsumAlgorithm', max_hits=1)
        finished = ctx.search('teuthology.log',
                              r'\[\s+(?:OK|FAILED)\s+\] \S*SyntheticMatrixCsumAlgorithm',
                              'SyntheticMatrixCsumAlgorithm', max_hits=1)
        if started and not finished:
            return done('objectstore-synthetic-csum-hang',
                        f'ceph_test_objectstore hung in SyntheticMatrixCsumAlgorithm{at(started[0])}: '
                        'the test started and never reported OK or FAILED, so the job ran '
                        'until the max job timeout',
                        started[0], ctx.last('killed'),
                        key='ceph_test_objectstore: SyntheticMatrixCsumAlgorithm hung',
                        test='SyntheticMatrixCsumAlgorithm')
    cmd = ctx.last('command')
    if hung_task == 'exec' and cmd and 'ceph daemon osd' in cmd.text and 'config set' in cmd.text:
        return done('ceph-daemon-config-set-hang',
                    f'the exec task hung running ceph daemon config set{at(cmd)}: '
                    'the admin socket client had no timeout and blocked indefinitely '
                    'on a restarting OSD',
                    cmd, ctx.last('killed'),
                    key='exec hung: ceph daemon config set on restarting OSD',
                    command=command)
    if hung_task == 'cephadm.shell':
        drain = ctx.search('teuthology.log', r'stderr:\+ ceph orch host drain (\S+)',
                           '+ ceph orch host drain', max_hits=1)
        killed = ctx.last('killed')
        if drain and killed:
            host = re.search(r'host drain (\S+)', drain[0].text).group(1)
            looping = re.compile(r'stderr:(osd\.\d+)\s+' + re.escape(host) +
                                 r"\s.*'!=' 'No daemons reported'")
            left = [h for h in ctx.between(max(1, killed.line - 400), killed.line)
                    if looping.search(h.text)]
            if left:
                who = looping.search(left[-1].text).group(1)
                labelled = ctx.search('teuthology.log', r'Added label _no_schedule to host ' +
                                      re.escape(host) + r'(?!\S)',
                                      'Added label _no_schedule to host', max_hits=6) or \
                           ctx.search('remote/*/log/*/ceph.cephadm.log*', r'Added label _no_schedule to host ' +
                                      re.escape(host) + r'(?!\S)',
                                      'Added label _no_schedule to host', max_hits=6)
                reconfigured = ctx.search('teuthology.log', r'Reconfiguring daemon ' + re.escape(who) +
                                          ' on ' + re.escape(host) + r'(?!\S)',
                                          f'Reconfiguring daemon {who} on ',
                                          max_hits=6) or \
                               ctx.search('remote/*/log/*/ceph.cephadm.log*', r'Reconfiguring daemon ' + re.escape(who) +
                                          ' on ' + re.escape(host) + r'(?!\S)',
                                          f'Reconfiguring daemon {who} on ',
                                          max_hits=6)
                removed = ctx.search('teuthology.log', r'Removing daemon ' + re.escape(who) + ' from ' +
                                     re.escape(host) + r'(?!\S)',
                                     f'Removing daemon {who} from ', max_hits=1) or \
                          ctx.search('remote/*/log/*/ceph.cephadm.log*', r'Removing daemon ' + re.escape(who) + ' from ' +
                                     re.escape(host) + r'(?!\S)',
                                     f'Removing daemon {who} from ', max_hits=1)
                # Reconfigured after the host was labelled, as the same log says.
                later = [r for r in reconfigured
                         if any(r.file == lab.file and r.line > lab.line for lab in labelled)]
                if later and not removed:
                    deployed = ctx.search('teuthology.log', r'Deploying daemon ' + re.escape(who) + ' on ' +
                                          re.escape(host) + r'(?!\S)',
                                          f'Deploying daemon {who} on ', max_hits=1) or \
                               ctx.search('remote/*/log/*/ceph.cephadm.log*', r'Deploying daemon ' + re.escape(who) + ' on ' +
                                          re.escape(host) + r'(?!\S)',
                                          f'Deploying daemon {who} on ', max_hits=1)
                    since = f', deployed{at(deployed[0])},' if deployed else ''
                    return done('host-drain-osd-not-scheduled',
                                f'"ceph orch host drain {host}"{at(drain[0])} never scheduled '
                                f'{who}{since} for removal: it was not yet in cephadm\'s daemon '
                                f'cache, so cephadm only reconfigured it{at(later[0])} and the '
                                f'test waited for {host} to have no daemons until the max job '
                                'timeout',
                                drain[0], deployed[0] if deployed else None, later[0],
                                left[-1], killed,
                                key='host drain: OSD not scheduled for removal, only reconfigured',
                                daemon=who)
        # rados/cephadm/osds rmdir-reactivate: "ceph cephadm osd activate" redeployed the OSD,
        # but the redeployed daemon crashed on every start and cephadm put it in error state,
        # so the test's wait for it to run never ended.
        found = osd_activate_redeployed_osd_crashed(ctx)
        if found:
            return found
    if hung_task == 'workunit' and command.startswith('find ') and 'rmdir' in command:
        err504 = ctx.search('teuthology.log',
                            r'git\.ceph\.com.*returned error: 504',
                            'git.ceph.com', 'error: 504')
        if err504:
            return done('workunit-clone-git-ceph-com-504',
                        f'the workunit task failed to clone the ceph repo from git.ceph.com'
                        f'{at(err504[0])}: git.ceph.com returned HTTP 504, so both git clone '
                        'attempts failed with status 128; the workunit left its scratch '
                        'directory behind, causing rmdir to fail during teardown',
                        err504[0],
                        key='workunit: git clone git.ceph.com: 504')
    failed = ctx.search('teuthology.log',
                        r"Command failed on \S+ with status 1: 'sudo systemctl start ceph-\S+@(osd\.\d+)'",
                        'sudo systemctl start ceph-')
    if failed:
        who = re.search(r'@(osd\.\d+)', failed[0].text).group(1)
        limited = ctx.search('teuthology.log',
                             r"ceph-\S+@" + re.escape(who) + r"\.service: Failed with result 'start-limit-hit'",
                             'start-limit-hit')
        if limited:
            return done('osd-start-limit-hit',
                        f'the thrasher could not revive {who}{at(failed[0])}: systemd refused to '
                        f'start its unit again ({short(limited[0].text, 120)}), so the OSD stayed '
                        'down and the job hung until the max job timeout',
                        failed[0], limited[0],
                        key='thrasher: systemctl start of OSD unit failed, start-limit-hit',
                        osd=who)
        spawn = ctx.search('teuthology.log',
                           r'systemd\[1\]: \S+@' + re.escape(who) +
                           r'\.service: Failed to spawn executor: Device or resource busy',
                           'Failed to spawn executor: Device or resource busy')
        barked = ctx.search('teuthology.log', r'daemon_watchdog:OSDThrasher failed',
                            'OSDThrasher failed')
        if spawn and barked:
            return done('osd-revive-systemd-spawn-failed',
                        f'the OSDThrasher could not revive {who}{at(failed[0])}: systemd could '
                        f'not fork the unit\'s start-pre task, "Device or resource '
                        f'busy"{at(spawn[0])}, so the thrasher failed and the daemon watchdog '
                        f'killed every daemon{at(barked[0])}; the command the job was left '
                        'running never came back from the dead cluster, and the job hung until '
                        'the max job timeout',
                        spawn[0], failed[0], barked[0], ctx.last('killed'),
                        key='OSD revive: systemctl start failed, systemd failed to spawn '
                            'executor, device busy',
                        systemd_error='Failed to spawn executor: Device or resource busy',
                        osd=who)
    if hung_task == 'osd_recovery' and command.startswith('rados -p rbd bench'):
        bench = ctx.search('teuthology.log', r'INFO:tasks\.osd_recovery:rados -p rbd bench 15 write',
                           'rados -p rbd bench 15 write', max_hits=1)
        down_pgs = ctx.search('remote/*/log/ceph.log.gz', r'Reduced data availability: \d+ pgs down',
                              'pgs down', max_hits=1)
        failed_osds = ctx.search('remote/*/log/ceph.log.gz', r'cluster \[INF\] (osd\.\d+) failed \(root=',
                                 ' failed (root=', max_hits=50)
        if bench and down_pgs:
            for down in failed_osds:
                who = re.search(r'(osd\.\d+) failed', down.text).group(1)
                boots = ctx.search(down.file, r'cluster \[INF\] ' + re.escape(who) + r' \S+ boot',
                                   ' boot', max_hits=200)
                if any(boot.line > down.line for boot in boots):
                    continue
                return done('osd-recovery-bench-waits-for-dead-osd',
                            f'the osd_recovery task hung in its second rados bench write{at(bench[0])}: '
                            f'{who} failed{at(down)} and never booted again, and the mon reported '
                            f'PGs down{at(down_pgs[0])}; the task waits for the bench before it '
                            'revives the OSD, so the job hung until the max job timeout',
                            bench[0], down, down_pgs[0],
                            key='osd_recovery: bench waits for a killed OSD the task revives only after the bench',
                            osd=who)
    # A crimson OSD that died on its pipeline stage's core assert while the ceph task's own
    # command waited on it, before the daemon watchdog was started (tracker 74203).
    found = crimson_pipeline_wrong_core(ctx)
    if found:
        return found
    # Crimson OSDs that never answered ceph_test_rados's copy_from ops, which crimson does
    # not support, so the workload waited on them forever (tracker 72512).
    found = crimson_copy_from_not_supported(ctx)
    if found:
        return found
    # A crimson OSD that aborted on std::clamp's bounds check in
    # PG::get_target_pg_log_entries, after a test set osd_min_pg_log_entries above
    # osd_max_pg_log_entries, while the command waited on it (tracker 84436).
    found = crimson_pg_log_entries_clamp(ctx)
    if found:
        return found
    return unknown('none of the failures this node knows')
# learned: 2026-10-30 bob-analyst, from yuriw-2026-08-04_13:05:43-rados-wip-yuri8-testing-20260803.202233-umbrella-distro-default-trial/429256, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-12 Bob, from skanta-2026-11-02_04:43:35-rados-wip-bharath18-testing-20261029.065635-main-distro-default-trial/701987, as qa_triage (bob+files) said
# learned: 2026-11-16 Bob, from skanta-2026-10-28_03:26:26-rados-wip-bharath28-testing-20261027.075645-squid-distro-default-trial/685220, as qa_triage (bob+files) said
# learned: 2026-11-16 Bob, from skanta-2026-10-28_03:26:26-rados-wip-bharath28-testing-20261027.075645-squid-distro-default-trial/685220, as a reviewer said
# learned: 2026-12-04 Claude, from skanta-2026-11-27_05:28:01-rados-wip-bharath4-testing-20261126.112938-main-distro-default-trial/799689, as the QA reviewers, via qa_triage (claude+files) said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845020, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845268, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845238, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844873, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844696, as Claude Code for aainscow, as the reviewer said
