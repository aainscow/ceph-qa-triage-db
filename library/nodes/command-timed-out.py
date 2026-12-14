import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, failure

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'skanta-2026-04-13_14:09:46-rados-wip-bharath11-testing-2026-04-13-1517-distro-default-trial/148640':
        'command/timed-out/thrasher-min-size-pgs-not-active',
    # osd.0 aborted on the pipeline's wrong-core assert; ceph health and ceph pg dump
    # timed out after the bark.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844830':
        'command/timed-out/crimson-pipeline-wrong-core',
    # The same abort in the first failed OSD's log; ceph status timed out after the bark.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845228':
        'command/timed-out/crimson-pipeline-wrong-core',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845324':
        'command/timed-out/crimson-pipeline-wrong-core',
    # osd_type/crimson rados/thrash-erasure-code-big: the OSDThrasher killed osd.6 and ran
    # the classic ceph-objectstore-tool on its store, which could not read the crimson OSD's
    # superblock; kill_osd raised and the watchdog barked, killing the monitors, so the
    # rados task's EC 'osd pool create', started after the tool ran, timed out.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844736':
        'command/timed-out/crimson-classic-objectstore-tool',
}

# The daemon watchdog's first report of a daemon that died by itself, and its bark,
# after which it kills every daemon, the monitors too: each ceph CLI call the task
# makes after that can only time out.
FIRST_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~\d+s'
OSD_NAME = r'^([\w-]+)\.osd\.(\d+)$'
BARK = r'daemon_watchdog:BARK! unmounting mounts and killing all daemons'
# A crimson OSD's abort on its pipeline stage's core, as only its own log has it: the
# function's line, with the op and the stage it entered, and the assert's expression,
# on the same line or, where other shards' writes split the message, on one of the next.
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
OP_OF = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'

# The host a command ran on, as teuthology logs the command.
RUN_ON = r'teuthology\.orchestra\.run\.([\w.-]+):> '
# The command the failure reason names, with its host and status.
COMMAND_FAILED = r"Command failed on (\S+) with status (\d+): '(.+)'\s*$"
# The OSDThrasher's kill_osd (qa/tasks/ceph_manager.py), with thrashosds'
# ceph_objectstore_tool on (the default), runs the classic ceph-objectstore-tool on the
# store of the OSD it has just killed, --op list-pgs first, and raises if it fails. The
# classic tool reads the OSD superblock as osd_superblock with snap 0 (':0#'), and a
# crimson OSD writes it with CEPH_NOSNAP, so on a crimson OSD, whatever its store, it finds
# none (trackers 84452 and 84441); the daemon watchdog then sees the thrasher fail and
# barks, and a command still waiting on the monitors, or run after, can only time out.
TOOL_RUN = (RUN_ON + r'.*\bceph-objectstore-tool --err-to-stderr .*--data-path '
            r'/var/lib/ceph/osd/([\w-]+)-(\d+) .*--op (\S+)')
TOOL_RAISED = r'(?:^|:)Exception: ceph-objectstore-tool: (.+?) failure with status (\d+)'
NO_SUPERBLOCK = (r'teuthology\.orchestra\.run\.([\w.-]+)\.stderr:'
                 r'Failure to read OSD superblock: (.+)$')
SUPERBLOCK_READ = r'read meta (#-1:\w+:::osd_superblock:0#) \S+ = (-\d+)$'
KILLED = r'tasks\.thrashosds\.thrasher:Killing osd (\d+), '
THRASHER_FAILED = r'daemon_watchdog:OSDThrasher failed'


def crimson_pipeline_wrong_core(ctx, fail):
    """done if the first daemon the watchdog reported failed, before it barked and before
    the command timed out, was a crimson OSD that aborted, in its own log, on the
    pipeline's stage.core == this_shard_id() assert in enter_maybe_sync at
    ConnectionPipeline::AwaitActive; None otherwise."""
    failed = ctx.search('teuthology.log', FIRST_FAILED, 'is failed for ~', max_hits=1)
    if not failed:
        return None
    who = re.match(OSD_NAME, re.search(FIRST_FAILED, failed[0].text).group(1))
    if not who:
        return None
    barked = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    if not barked or not failed[0].line < barked[0].line < fail.line:
        return None
    cluster, osd = who.groups()
    for log in (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
                f'remote/*/log/*/{cluster}-osd.{osd}.log.gz'):
        function = ctx.search(log, PIPELINE_FUNCTION, 'PipelineHandle::enter_maybe_sync(',
                              max_hits=1)
        if not function:
            continue
        asserted = ctx.search(log, PIPELINE_ASSERT, 'stage.core == seastar::this_shard_id()',
                              max_hits=1)
        if not asserted or asserted[0].file != function[0].file or \
                not 0 <= asserted[0].line - function[0].line <= 3:
            return None
        if 'AwaitActive' not in function[0].text + asserted[0].text:
            return None
        op = re.search(OP_OF, function[0].text)
        what = f'a {op.group(1)}' if op else 'an op'
        lines = [failed[0], function[0]]
        if asserted[0].line != function[0].line:
            lines.append(asserted[0])
        lines += [barked[0], fail]
        command = ctx.facts.get('command', 'the command')
        return done(
            'crimson-pipeline-wrong-core',
            f'osd.{osd}, the first daemon the watchdog reported failed{at(failed[0])}, had '
            'aborted in its own log on "Assertion `stage.core == seastar::this_shard_id()\' '
            f'failed" in crimson::PipelineHandle::enter_maybe_sync: {what} entered '
            'ConnectionPipeline::AwaitActive on another shard than the stage\'s. The watchdog '
            f'barked{at(barked[0])} and killed every daemon, the monitors too, so "{command}" '
            'got no answer and timed out',
            *lines,
            key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
            daemon=f'osd.{osd}', daemon_type='osd', cluster=cluster,
            assert_function='PipelineHandle::enter_maybe_sync',
            assertion='stage.core == seastar::this_shard_id()',
            source='crimson/common/operation.h',
            stage='ConnectionPipeline::AwaitActive', log=asserted[0].file,
            **({'op': op.group(1)} if op else {}))
    return None


def crimson_classic_objectstore_tool(ctx, fail):
    """done if, in a crimson job, the OSDThrasher's kill_osd ran the classic
    ceph-objectstore-tool on the store of an OSD it had stopped, the tool then said, on
    that host, that it could not read the OSD's superblock, kill_osd raised on it, and the
    daemon watchdog saw the OSDThrasher fail and barked, all no later than the failure,
    with no daemon the watchdog reported dead by itself before; and the command that timed
    out was started, on the host the failure reason names, after the tool ran, so that
    nothing it waited for had gone wrong before (trackers 84452 and 84441); None
    otherwise. The bark killed the monitors, so the command could get no answer."""
    if 'crimson' not in ctx.job.description:
        return None
    reason = re.search(COMMAND_FAILED, ctx.job.reason.strip())
    if not reason or reason.group(2) != '124':
        return None
    host, code, command = reason.groups()
    raised = ctx.search('teuthology.log', TOOL_RAISED, 'Exception: ceph-objectstore-tool: ',
                        max_hits=1)
    if not raised or raised[0].line > fail.line:
        return None
    unread = [h for h in ctx.search('teuthology.log', NO_SUPERBLOCK,
                                    'Failure to read OSD superblock', max_hits=1)
              if h.line < raised[0].line]
    if not unread:
        return None
    runs = [h for h in ctx.search('teuthology.log', TOOL_RUN,
                                  'ceph-objectstore-tool --err-to-stderr', max_hits=3)
            if h.line < unread[0].line]
    if not runs:
        return None
    run = runs[-1]
    tool_host, cluster, osd, op = re.search(TOOL_RUN, run.text).groups()
    if re.search(NO_SUPERBLOCK, unread[0].text).group(1) != tool_host:
        return None
    # A daemon that died by itself first, such as a crimson OSD that aborted, is the cause.
    died = ctx.search('teuthology.log', FIRST_FAILED, 'is failed for ~', max_hits=1)
    if died and died[0].line < raised[0].line:
        return None
    gave_up = [h for h in ctx.search('teuthology.log', THRASHER_FAILED, 'OSDThrasher failed',
                                     max_hits=1)
               if raised[0].line < h.line <= fail.line]
    barked = [h for h in ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts',
                                    max_hits=1)
              if raised[0].line < h.line <= fail.line]
    if not gave_up or not barked:
        return None
    # The failed command's own start, as teuthology logged it on its host: after the tool
    # ran, and so before or after the bark, but never stuck before the thrasher failed.
    started = [h for h in ctx.search('teuthology.log',
                                     r'teuthology\.orchestra\.run\.' + re.escape(host) +
                                     r':> ' + re.escape(command) + r'\s*$',
                                     command, max_hits=50)
               if h.line < fail.line]
    if not started or started[-1].line < run.line:
        return None
    began = started[-1]
    killed = [h for h in ctx.search('teuthology.log', KILLED, 'thrasher:Killing osd ',
                                    max_hits=3)
              if h.line < run.line and re.search(KILLED, h.text).group(1) == osd]
    meta = [h for h in ctx.search('teuthology.log', SUPERBLOCK_READ, 'osd_superblock:0# ',
                                  max_hits=2)
            if run.line < h.line <= unread[0].line]
    what, tool_status = re.search(TOOL_RAISED, raised[0].text).groups()
    error = re.search(NO_SUPERBLOCK, unread[0].text).group(2)
    looked = ''
    if meta:
        wanted, got = re.search(SUPERBLOCK_READ, meta[0].text).groups()
        looked = f' (it read {wanted} and got {got})'
    stopped = f' killed osd.{osd}{at(killed[-1])} and' if killed else ''
    name = ctx.facts.get('command', 'the command')
    return done(
        'crimson-classic-objectstore-tool',
        f'the OSDThrasher{stopped} ran the classic ceph-objectstore-tool --op {op} on the '
        f'store of osd.{osd}{at(run)}, as its kill_osd does with each OSD it stops. osd.{osd} '
        'is a crimson OSD, and the tool could not read its superblock: "Failure to read OSD '
        f'superblock: {error}"{at(unread[0])}{looked}. The classic tool looks for the '
        'superblock with snap 0, and a crimson OSD writes it with CEPH_NOSNAP, so it fails '
        f'on every crimson OSD. kill_osd raised "ceph-objectstore-tool: {what} failure with '
        f'status {tool_status}", and the daemon watchdog saw the OSDThrasher fail'
        f'{at(gave_up[0])} and barked, killing every daemon, the monitors too. "{name}", '
        f'started{at(began)}, after the tool ran, could then get no answer and timed out',
        killed[-1] if killed else None, run, meta[0] if meta else None, unread[0],
        raised[0], gave_up[0], barked[0], began, fail,
        key='crimson OSD: the thrasher ran the classic ceph-objectstore-tool, which cannot '
            'read its superblock',
        osd_type='crimson', daemon=f'osd.{osd}', daemon_type='osd', cluster=cluster,
        tool='ceph-objectstore-tool', tool_op=op, thrasher_failure='kill_osd',
        tool_error='Failure to read OSD superblock',
    )


@node('command/timed-out', 'Why did the command time out?')
def command_timed_out(ctx):
    failed = ctx.search('teuthology.log',
                        r'daemon_watchdog:OSDThrasher failed',
                        'OSDThrasher failed')
    waited = ctx.search('teuthology.log',
                        r"'check for active or peered' reached maximum tries",
                        'check for active or peered')
    if failed and waited:
        return done('thrasher-min-size-pgs-not-active',
                    f'the OSDThrasher failed{at(failed[0])}: PGs did not become active or peered '
                    f'after killing OSDs{at(waited[0])}, so the watchdog killed all daemons and '
                    'subsequent ceph CLI calls timed out',
                    failed[0], waited[0],
                    key='OSDThrasher test_pool_min_size: PGs not active or peered',
                    thrasher_failure='test_pool_min_size')
    # A crimson OSD died first, on the pipeline's wrong-core assert, and the watchdog then
    # killed the cluster: the crash is only in that OSD's own log.
    fail = failure(ctx)
    found = crimson_pipeline_wrong_core(ctx, fail) if fail else None
    if found:
        return found
    # A crimson job whose OSDThrasher ran the classic ceph-objectstore-tool on a crimson
    # OSD it had killed: the tool could not read the superblock, the thrasher failed, and
    # the watchdog barked and killed the monitors while the command waited on them.
    found = crimson_classic_objectstore_tool(ctx, fail) if fail else None
    if found:
        return found
    return unknown('none of the command timeouts this node knows')
# learned: 2026-10-30 bob-analyst, from skanta-2026-04-13_14:09:46-rados-wip-bharath11-testing-2026-04-13-1517-distro-default-trial/148640, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-12 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844830, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844736, as Claude Code for aainscow, as the reviewer said
