import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, before, failure

EXAMPLES = {
    'skanta-2026-09-20_02:51:43-rados-wip-bharath22-testing-20260920.002814-main-distro-default-trial/570342': 'timeout/slow-ops/osd-auth-failure',
    'skanta-2026-10-17_23:46:38-rados-wip-bharath17-testing-20261016.230103-main-distro-default-trial/651179': 'timeout/slow-ops/no-recovery-progress',
    'skanta-2026-06-04_15:14:33-rados-wip-bharath7-testing-2026-06-04-1630-distro-default-trial/265644': 'timeout/slow-ops/no-recovery-progress',
    'skanta-2026-09-18_23:45:18-rados-wip-bharath3-testing-20260918.154843-main-distro-default-trial/568204': 'timeout/slow-ops/no-recovery-progress',
    'skanta-2026-04-26_13:06:36-rados-wip-bharath20-testing-2026-04-26-1249-squid-distro-default-trial/178964': 'timeout/slow-ops/slow-ping-time',
    'skanta-2026-11-22_04:34:40-rados-wip-bharath20-testing-20261121.130433-main-distro-default-trial/781122': 'timeout/slow-ops/new-pool-creating-incomplete',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844794': 'timeout/slow-ops/crimson-pipeline-wrong-core',
    # radosbench's wait in full_sequential gave up (MaxWhileTries) at 08:18:41; crimson osd.8
    # and osd.14, the first OSDs the watchdog reported dead (06:57:31, 40 s after they
    # started), had died long before, osd.8 on the pipeline's wrong-core assert for a
    # RemotePeeringEvent at AwaitActive, and the watchdog barked at 07:02:33 (tracker 74203).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845072': 'timeout/slow-ops/crimson-pipeline-wrong-core',
    # osd_type/crimson rados/thrash workloads/redirect: crimson dropped the workload's
    # copy_from ops (slow ops from 07:08:44), then the OSDThrasher killed osd.3 (07:14:51) and
    # ran the classic ceph-objectstore-tool --op list-pgs on its store; the tool could not read
    # the crimson OSD's superblock, kill_osd raised, and the daemon watchdog barked (07:14:57).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845095': 'timeout/slow-ops/crimson-classic-objectstore-tool',
}

PG_LINE = re.compile(r"ceph_manager\.ceph:\{'pgid': '(\d+)\.[0-9a-f]+',.*?'state': '([^']*)'")


def creating_incomplete(ctx):
    """The thrasher's wait_for_recovery failed, and every PG it dumped as not
    recovered was one new pool's, still creating+incomplete: the pool's PGs could
    never be placed, so nothing could recover."""
    asserted = ctx.search(
        'teuthology.log',
        r'AssertionError: wait_for_recovery: failed before timeout expired',
        'wait_for_recovery: failed before timeout expired',
        max_hits=1,
    )
    if not asserted:
        return None
    window = ctx.between(max(1, asserted[0].line - 400), asserted[0].line, 'teuthology.log')
    dumps = [h for h in window if 'dumping pgs not recovered yet' in h.text]
    if not dumps:
        return None
    dump = dumps[-1]
    pgs = []
    for hit in window:
        if hit.line <= dump.line:
            continue
        found = PG_LINE.search(hit.text)
        if found:
            pgs.append((hit, found.group(1), found.group(2)))
    if not pgs:
        return None
    if any(item[2] != 'creating+incomplete' for item in pgs):
        return None
    pools = sorted({item[1] for item in pgs})
    if len(pools) != 1:
        return None
    return dump, pgs[0][0], asserted[0], pools[0], len(pgs)


# The daemon watchdog's report of a daemon that died by itself (it does not report the OSDs
# the thrasher stops), with how long since it first saw it so: ~0s the first time.
WATCHDOG_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~(\d+)s'
OSD_NAME = r'^([\w-]+)\.osd\.(\d+)$'
BARK = r'daemon_watchdog:BARK! unmounting mounts and killing all daemons'
# The host a command ran on, as teuthology logs the command.
RUN_ON = r'teuthology\.orchestra\.run\.([\w.-]+):> '
# A crimson OSD's abort on its pipeline stage's core (tracker 74203), as only its own log has
# it: glibc's assert line, "ceph-osd: ./src/crimson/common/operation.h:N: ...
# crimson::PipelineHandle::enter_maybe_sync(...) [with OpT = crimson::osd::RemotePeeringEvent;
# T = crimson::osd::ConnectionPipeline::AwaitActive; ...]: Assertion `stage.core ==
# seastar::this_shard_id()' failed.", whose expression other shards' writes may push to one
# of the next lines; then, where the process lived to flush it, the crash handler's
# 'Aborting Got SIGABRT on shard N'.
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
OP_OF = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'
ABORTED = (r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \[shard \d+:\w+\] osd - '
           r'Aborting Got SIGABRT on shard \d+')
# When a crimson OSD logged a line, and when teuthology logged one.
OSD_TIME = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard \d+:'
LOG_TIME = r'^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)'
# How many seconds later than the watchdog's report an OSD's own log may date its abort: the
# OSD's host and teuthology's stamp their lines by their own clocks.
SKEW = 5


def stamp(pattern, hit):
    """When hit was logged, by pattern, as 'YYYY-MM-DD HH:MM:SS'; '' if it does not say."""
    found = re.search(pattern, hit.text) if hit else None
    return f'{found.group(1)} {found.group(2)}' if found else ''


def clock(time):
    """A stamp's time as (day, seconds into it), which compare as time does."""
    hours, minutes, seconds = time[11:].split(':')
    return time[:10], int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def first_failed_osds(ctx, fail):
    """[(cluster, osd, line)] of the OSDs in the daemon watchdog's first report of
    daemons that died by themselves, if that report came before the job failed."""
    found = []
    for hit in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=8):
        seen = re.search(WATCHDOG_FAILED, hit.text)
        if seen.group(2) != '0' or hit.line > fail.line:
            break
        who = re.match(OSD_NAME, seen.group(1))
        if who:
            found.append((who.group(1), who.group(2), hit))
    return found


def osd_start(ctx, cluster, osd):
    """(log, starts): the archive's path of an OSD's own log, under the host the ceph task
    started it on (its start command in teuthology.log), and how many times it was started
    (at most 2); ('', 0) if teuthology.log does not start it."""
    path = f'/var/log/ceph/{cluster}-osd.{osd}.log'
    started = ctx.search('teuthology.log',
                         RUN_ON + r'.*daemon-helper \w+ .*ceph-osd .*-i ' + osd + r' 2>> '
                         + re.escape(path) + '$',
                         path, max_hits=2)
    if not started:
        return '', 0
    host = re.search(RUN_ON, started[0].text).group(1)
    return f'remote/{host}/log/{cluster}-osd.{osd}.log.gz', len(started)


def crimson_pipeline_wrong_core(ctx, wait):
    """done if, in a crimson job, an OSD of the daemon watchdog's first report of daemons
    that died by themselves, before the watchdog barked and before the job failed, had
    aborted in its own log on the pipeline's stage.core == this_shard_id() assert in
    PipelineHandle::enter_maybe_sync at ConnectionPipeline::AwaitActive, no later than the
    report (or, where its log does not date the abort, in the only life teuthology gave it);
    None otherwise. The dead OSDs then stalled the ops, and the bark and the wait's
    timeout followed from them."""
    if 'crimson' not in ctx.job.description:
        return None
    fail = failure(ctx)
    if not fail:
        return None
    first = first_failed_osds(ctx, fail)
    if not first:
        return None
    barked = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    if not barked or not first[0][2].line < barked[0].line <= fail.line:
        return None
    for cluster, osd, watched in first:
        log, starts = osd_start(ctx, cluster, osd)
        if not log:
            continue
        function = ctx.search(log, PIPELINE_FUNCTION, 'PipelineHandle::enter_maybe_sync(',
                              max_hits=1)
        if not function:
            continue
        crashed = function[0]
        near = ctx.between(max(1, crashed.line - 40), crashed.line + 3, crashed.file)
        following = [h for h in near if crashed.line <= h.line <= crashed.line + 3]
        asserted = [h for h in following if re.search(PIPELINE_ASSERT, h.text)]
        aborted = [h for h in following if h.line > crashed.line and re.search(ABORTED, h.text)]
        if not asserted and not aborted:
            continue
        if 'AwaitActive' not in crashed.text + ''.join(h.text for h in asserted[:1]):
            continue
        # When it aborted: the crash handler's line just after the assert, or else the last
        # line before the assert that says when it was logged. It must be no later than the
        # watchdog's report of the OSD, so that this abort is the death it reported.
        timed = [h for h in near if h.line < crashed.line and re.search(OSD_TIME, h.text)]
        shown = aborted[0] if aborted else (timed[-1] if timed else None)
        died_at = stamp(OSD_TIME, shown)
        seen_at = stamp(LOG_TIME, watched)
        if died_at and seen_at:
            day, second = clock(died_at)
            seen_day, seen_second = clock(seen_at)
            if (day, second) > (seen_day, seen_second + SKEW):
                continue
        elif starts != 1:
            continue
        op = re.search(OP_OF, crashed.text)
        what = f'a {op.group(1)}' if op else 'an op'
        stage = op.group(2) if op else 'its pipeline stage'
        lines = [watched, crashed]
        if asserted and asserted[0].line != crashed.line:
            lines.append(asserted[0])
        lines += aborted[:1] + [barked[0], fail]
        names = ', '.join(f'osd.{item[1]}' for item in first)
        them = 'them' if len(first) > 1 else 'it'
        died = f' at {died_at[11:]}' if died_at else ''
        task = ctx.facts.get('task', '')
        waited = f"the {task} task's wait" if task else 'the wait'
        sentence = (
            f'The daemon watchdog first reported {names} dead{at(watched)}, though the '
            f'thrasher had not stopped {them}: osd.{osd}\'s own log shows it had aborted{died} '
            'on "Assertion `stage.core == seastar::this_shard_id()\' failed" in '
            'crimson::PipelineHandle::enter_maybe_sync (src/crimson/common/operation.h), '
            f"{what} entering {stage} on another shard than the stage's (tracker 74203). A "
            'crimson OSD writes its crash only to its own log, so teuthology.log shows only the '
            'watchdog\'s reports. With the dead OSDs\' PGs unable to peer, the ops stalled; the '
            f'watchdog barked{at(barked[0])} and killed every daemon, so {waited} could only '
            f'run out ({wait})')
        facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                 'assert_function': 'PipelineHandle::enter_maybe_sync',
                 'assertion': 'stage.core == seastar::this_shard_id()',
                 'source': 'crimson/common/operation.h', 'log': crashed.file, 'wait': wait}
        if op:
            facts['op'] = op.group(1)
            facts['stage'] = op.group(2)
        return done(
            'crimson-pipeline-wrong-core',
            sentence,
            *lines,
            key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
            **facts,
        )
    return None


def crimson_classic_objectstore_tool(ctx, fail, wait):
    """done if, in a crimson job, the OSDThrasher's kill_osd ran the classic
    ceph-objectstore-tool on the store of an OSD it had stopped, the tool then said, on
    that host, that it could not read the OSD's superblock, kill_osd raised on it, and the
    daemon watchdog saw the OSDThrasher fail and barked, all no later than the failure,
    with no daemon the watchdog reported dead by itself before (trackers 84452 and 84441);
    None otherwise. kill_osd (qa/tasks/ceph_manager.py), with thrashosds'
    ceph_objectstore_tool on (the default), runs the tool on each OSD it stops, --op
    list-pgs first. The classic tool reads the superblock as osd_superblock with snap 0
    (':0#'), and a crimson OSD writes it with CEPH_NOSNAP, so it cannot read any crimson
    OSD's. timeout/unexplained reads the same chain; a job comes here instead where the
    cluster had slow ops before the failure, such as crimson's dropped copy-from ops
    (tracker 72512), which did not end it: the bark did."""
    if 'crimson' not in ctx.job.description:
        return None
    tool_run = (RUN_ON + r'.*\bceph-objectstore-tool --err-to-stderr .*--data-path '
                r'/var/lib/ceph/osd/([\w-]+)-(\d+) .*--op (\S+)')
    tool_raised = r'(?:^|:)Exception: ceph-objectstore-tool: (.+?) failure with status (\d+)'
    no_superblock = (r'teuthology\.orchestra\.run\.([\w.-]+)\.stderr:'
                     r'Failure to read OSD superblock: (.*)$')
    # The tool's error, "(2) No such file or directory". Its debug output goes to the same
    # stderr and may be written in the middle of its message: the error then starts one of
    # the next lines of that host, run into the time stamp of the next debug line.
    error_text = r'\((\d+)\) ([A-Za-z][A-Za-z ]*?)\s*(?=\d{4}-\d\d-\d\dT|$)'
    superblock_read = r'read meta (#-1:\w+:::osd_superblock:0#) \S+ = (-\d+)$'
    killing = r'tasks\.thrashosds\.thrasher:Killing osd (\d+), '
    raised = ctx.search('teuthology.log', tool_raised, 'Exception: ceph-objectstore-tool: ',
                        max_hits=1)
    if not raised or raised[0].line > fail.line:
        return None
    unread = [h for h in ctx.search('teuthology.log', no_superblock,
                                    'Failure to read OSD superblock', max_hits=1)
              if h.line < raised[0].line]
    if not unread:
        return None
    runs = [h for h in ctx.search('teuthology.log', tool_run,
                                  'ceph-objectstore-tool --err-to-stderr', max_hits=3)
            if h.line < unread[0].line]
    if not runs:
        return None
    run = runs[-1]
    host, cluster, osd, op = re.search(tool_run, run.text).groups()
    told = re.search(no_superblock, unread[0].text)
    if told.group(1) != host:
        return None
    # A daemon that died by itself first, such as a crimson OSD that aborted, is the cause.
    died = ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=1)
    if died and died[0].line < raised[0].line:
        return None
    gave_up = [h for h in ctx.search('teuthology.log', r'daemon_watchdog:OSDThrasher failed',
                                     'OSDThrasher failed', max_hits=1)
               if raised[0].line < h.line <= fail.line]
    barked = [h for h in ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts',
                                    max_hits=1)
              if raised[0].line < h.line <= fail.line]
    if not gave_up or not barked:
        return None
    killed = [h for h in ctx.search('teuthology.log', killing, 'thrasher:Killing osd ',
                                    max_hits=3)
              if h.line < run.line and re.search(killing, h.text).group(1) == osd]
    # The tool's debug line of the read, which its interleaved output may put after the
    # line of its failure, but before kill_osd raised.
    meta = [h for h in ctx.search('teuthology.log', superblock_read, 'osd_superblock:0# ',
                                  max_hits=2)
            if run.line < h.line < raised[0].line]
    error = re.match(error_text, told.group(2))
    said = unread[0]
    if not error:
        said = None
        prefix = f'teuthology.orchestra.run.{host}.stderr:'
        for hit in ctx.between(unread[0].line + 1, unread[0].line + 40, 'teuthology.log'):
            start = hit.text.find(prefix)
            if start >= 0:
                error = re.match(error_text, hit.text[start + len(prefix):])
            if error:
                said = hit
                break
    what, status = re.search(tool_raised, raised[0].text).groups()
    looked = ''
    if meta:
        wanted, code = re.search(superblock_read, meta[0].text).groups()
        looked = f' (it read {wanted} and got {code})'
    message = 'Failure to read OSD superblock'
    if error:
        message += f': ({error.group(1)}) {error.group(2)}'
    stopped = f' killed osd.{osd}{at(killed[-1])} and' if killed else ''
    slow = before(ctx.hits('slow_ops'), fail.line)
    slowly = ''
    if slow:
        slowly = (f' The slow ops the health polls showed from{at(slow[0])} on did not end '
                  'the job: the bark did')
    lines = [killed[-1] if killed else None, run, meta[0] if meta else None, unread[0]]
    if said and said.line != unread[0].line:
        lines.append(said)
    lines += [raised[0], gave_up[0], barked[0], fail]
    return done(
        'crimson-classic-objectstore-tool',
        f'The OSDThrasher{stopped} ran the classic ceph-objectstore-tool --op {op} on the '
        f'store of osd.{osd}{at(run)}, as its kill_osd does with each OSD it stops. osd.{osd} '
        f'is a crimson OSD, and the tool could not read its superblock: "{message}"'
        f'{at(unread[0])}{looked}. The classic tool looks for the superblock with snap 0, and '
        'a crimson OSD writes it with CEPH_NOSNAP, so it fails on every crimson OSD (tracker '
        f'84452). kill_osd raised "ceph-objectstore-tool: {what} failure with status '
        f'{status}", and the daemon watchdog saw the OSDThrasher fail{at(gave_up[0])} and '
        f'barked, killing every daemon, so the job could only fail.{slowly}',
        *[h for h in lines if h],
        key='crimson OSD: the thrasher ran the classic ceph-objectstore-tool, which cannot '
            'read its superblock',
        osd_type='crimson', daemon=f'osd.{osd}', daemon_type='osd', cluster=cluster,
        tool='ceph-objectstore-tool', tool_op=op, thrasher_failure='kill_osd',
        tool_error='Failure to read OSD superblock', wait=wait,
    )


@node('timeout/slow-ops', 'What blocked the ops, so that the wait timed out?')
def timeout_slow_ops(ctx):
    wait = ctx.facts.get('wait', '')
    barked = re.search(r'WatchDog barked due to Daemon ceph\.osd\.(\d+) has failed', wait)
    if barked:
        # The watchdog only reports that an OSD was down; its own log says why. A crimson
        # OSD that aborted on the pipeline stage's core assert died before anything stalled.
        osd = barked.group(1)
        crash = ctx.search(
            f'remote/*/log/ceph-osd.{osd}.log.gz',
            r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync.*RemotePeeringEvent.*AwaitActive',
            'enter_maybe_sync',
            max_hits=1,
        )
        if crash:
            return done(
                'crimson-pipeline-wrong-core',
                f'osd.{osd} aborted{at(crash[0])} in PipelineHandle::enter_maybe_sync (a '
                'RemotePeeringEvent entering ConnectionPipeline::AwaitActive on the wrong '
                'shard), before the watchdog barked: the dead OSD stalled the cluster, and '
                'the slow ops and the timeout followed',
                crash[0],
                key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
                wait=wait,
                assert_function='PipelineHandle::enter_maybe_sync',
            )
        return unknown('none of the failures this node knows')
    if wait == 'MaxWhileTries':
        # The task's own wait gave up, but the thrasher's wait_for_recovery had
        # failed first: if every PG left unrecovered belongs to one new pool
        # stuck creating+incomplete, the pool could never be placed (too few
        # OSDs in for its EC width), and the rest followed from that.
        found = creating_incomplete(ctx)
        if found:
            dump, pg, asserted, pool, count = found
            return done(
                'new-pool-creating-incomplete',
                f'wait_for_recovery failed{at(asserted)} because all {count} PGs it was still '
                f'waiting for belonged to pool {pool}, stuck creating+incomplete{at(pg)}: '
                'a pool created during thrashing whose PGs could never be placed, '
                'so the watchdog killed the cluster and MaxWhileTries followed',
                asserted,
                dump,
                pg,
                key='wait_for_recovery: new pool PGs stuck creating+incomplete',
                wait=wait,
                stuck_state='creating+incomplete',
            )
        # The workload's own wait (radosbench's, in full_sequential) ran out because crimson
        # OSDs had died on the pipeline's wrong-core assert (tracker 74203) and the watchdog
        # had then killed every daemon.
        crimson = crimson_pipeline_wrong_core(ctx, wait)
        if crimson:
            return crimson
        return unknown('none of the failures this node knows')
    if wait == 'wait_until_healthy':
        # The health polls just before the wait gave up still show the slow
        # heartbeat checks as raised: the nodes cannot reach each other quickly.
        fail = failure(ctx)
        if not fail:
            return unknown('none of the failures this node knows')
        window = ctx.between(max(1, fail.line - 300), fail.line)
        ping = [h for h in window if re.search(
            r'"OSD_SLOW_PING_TIME_(BACK|FRONT)":\{"severity":"HEALTH_WARN"', h.text)]
        if ping:
            return done(
                'slow-ping-time',
                f'{wait} timed out because OSD_SLOW_PING_TIME_BACK/FRONT stayed raised in '
                f'every health poll up to the end{at(ping[-1])}: the OSDs\' heartbeat pings '
                'took far too long (slow nodes or network), and the slow ops were a symptom',
                ping[-1],
                key='wait_until_healthy: OSD_SLOW_PING_TIME still raised',
                wait=wait,
            )
        return unknown('none of the failures this node knows')
    if wait not in ('wait_for_recovery', 'wait_for_clean'):
        # Such as the watchdog's bark on the OSDThrasher's exception itself: in a crimson
        # job, the thrasher's classic ceph-objectstore-tool cannot read a crimson OSD's
        # superblock (tracker 84452), whatever slow ops came before.
        fail = failure(ctx)
        found = crimson_classic_objectstore_tool(ctx, fail, wait) if fail else None
        if found:
            return found
        return unknown('none of the failures this node knows')
    bad_auth = ctx.search(
        'remote/*/log/ceph-osd.*.log.gz',
        r'could not find secret_id=\d+|could not get service secret for service osd secret_id=\d+|handle_auth_bad_method.*\(13\) Permission denied',
        'could not find secret_id',
        'could not get service secret',
        'handle_auth_bad_method',
    )
    if bad_auth:
        # Stray auth errors of revived OSDs are not the cause: the monitors must
        # also have marked several OSDs down for lack of beacons (a cascade of
        # lockouts), not just one.
        no_beacon = ctx.search(
            'remote/*/log/ceph-mon.*.log.gz',
            r'no beacon from osd',
            'no beacon from osd',
            max_hits=20,
        )
        marked = set()
        for hit in no_beacon:
            found = re.search(r'no beacon from (osd\.\d+)', hit.text)
            if found:
                marked.add(found.group(1))
        if len(marked) >= 2:
            return done(
                'osd-auth-failure',
                f'OSDs failed authentication with monitors{at(bad_auth[0])}: auth secret rotation '
                'prevented ticket renewal, causing OSDs to stop beacons and be marked down',
                bad_auth[0],
                no_beacon[0],
                key='OSD auth failure: secret_id not found',
                wait=wait,
            )
    no_progress = ctx.search(
        'teuthology.log',
        r'no progress seen, keeping timeout for now',
        'no progress seen',
    )
    if no_progress:
        return done(
            'no-recovery-progress',
            f'{wait} timed out: the cluster made no recovery progress despite slow ops'
            f'{at(no_progress[0])}',
            no_progress[0],
            key=f'{wait}: no recovery progress',
            wait=wait,
        )
    return unknown('none of the failures this node knows')
# learned: 2026-12-09 Claude, from skanta-2026-11-22_04:34:40-rados-wip-bharath20-testing-20261121.130433-main-distro-default-trial/781122, as qa_triage (claude+files) said
# learned: 2026-12-12 bob-analyst, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844794, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845072, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845095, as Claude Code for aainscow, as the reviewer said
