import re

from qa_triage.tree.core import done, node, unknown, when
from qa_triage.tree.common import at, failure, short

EXAMPLES = {
    'skanta-2026-09-09_16:03:40-rados-wip-bharath14-testing-20260909.090422-main-distro-default-trial/546238': 'timeout/unexplained/thrasher-wait-for-recovery-failed',
    'jenkins-build-2026-09-17_06:05:09-rados-main-distro-default-trial/563110': 'timeout/unexplained/thrasher-min-size-pgs-not-active',
    'skanta-2026-04-21_10:56:08-rados-wip-bharath2-testing-2026-04-21-1241-distro-default-trial/165894': 'timeout/unexplained/registry-pull-failed',
    'skanta-2026-05-07_14:11:34-rados-wip-bharath15-testing-2026-05-07-0507-distro-default-trial/197901': 'timeout/unexplained/thrasher-min-size-list-remove',
    'skanta-2026-04-21_10:56:08-rados-wip-bharath2-testing-2026-04-21-1241-distro-default-trial/166131': 'timeout/unexplained/osds-not-deployed',
    'jayaprakash-2026-04-29_15:21:37-rados-wip-jaya-bs-testing-tentacle-29-04-2026-distro-default-trial/185886': 'timeout/unexplained/host-config-key-missing',
    'jayaprakash-2026-06-19_10:43:50-rados-wip-jaya-bs-testing-18-06-2026-distro-default-trial/300531': 'timeout/unexplained/thrasher-wait-for-clean-pg-down',
    'skanta-2026-11-22_04:11:52-rados-wip-bharath29-testing-20261121.045602-main-distro-default-trial/780881': 'timeout/unexplained/osd-revive-systemd-spawn-failed',
    # osd.5 and osd.13 aborted on the pipeline's wrong-core assert; the thrasher then waited
    # on dead osd.13's admin socket until it gave up, and the watchdog barked.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844859': 'timeout/unexplained/crimson-pipeline-wrong-core',
    # crimson osd.7 sent its one boot on its mon.a session, the session reset 6 ms later
    # (mon.a dropped the boot as a stray message), and osd.7 stayed booting until
    # wait_until_osds_up gave up at 15 of 16 OSDs.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845172': 'timeout/unexplained/crimson-osd-boot-not-resent',
    # osd_type/crimson with msgr/async-v1only: the monmap had only v1 addresses, osd.0 found
    # no monitor compatible with its msgr2-only messenger, and no OSD ever booted, so the
    # ceph task's wait_until_osds_up gave up at 0 of 3.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844989': 'timeout/unexplained/crimson-msgr-v1-only',
    # osd_type/crimson rados/thrash: the OSDThrasher killed osd.15 and ran the classic
    # ceph-objectstore-tool --op list-pgs on its store; the tool could not read the crimson
    # OSD's superblock, kill_osd raised, and the daemon watchdog barked.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844685': 'timeout/unexplained/crimson-classic-objectstore-tool',
    # osd_type/crimson rados/singleton divergent_priors2: the test waited on
    # 'set_recovery_delay 100000' on osd.0's admin socket; the crimson OSD has no such
    # command, so all 16 tries were answered 'admin_socket: invalid command', and
    # wait_run_admin_socket gave up with 'timed out waiting for admin_socket to appear'.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844751': 'timeout/unexplained/crimson-admin-socket-invalid-command',
}

# The daemon watchdog's report of a daemon that exited by itself (it does not report the
# OSDs the thrasher stops), with how long since it first saw it so: ~0s the first time.
WATCHDOG_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~(\d+)s'
OSD_NAME = r'^([\w-]+)\.osd\.(\d+)$'
BARK = r'daemon_watchdog:BARK! unmounting mounts and killing all daemons'
# The host a command ran on, as teuthology logs the command.
RUN_ON = r'teuthology\.orchestra\.run\.([\w.-]+):> '
# A crimson OSD's abort on its pipeline stage's core, as only its own log has it: the
# function's line, with the op and the stage it entered, and the assert's expression,
# on the same line or, where other shards' writes split the message, on one of the next.
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
OP_OF = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'
# The thrasher's give-up on an OSD's admin socket, with the OSD it waited for.
ADMIN_SOCKET = r'^Exception: timed out waiting for admin_socket to appear after osd\.(\d+) restart'

# A crimson OSD that can reach no monitor. The monmap, as the ceph task logs it, has only
# msgr v1 addresses (msgr/async-v1only sets ms bind msgr2 and mon_bind_msgr2 false), and
# crimson's messenger speaks only msgr2, so its MonClient skips every monitor and hunts
# again, forever: no OSD boots, and the wait for the OSDs to come up gives up.
MON_ADDRS = r'DEBUG:tasks\.ceph:Ceph mon addresses: (\[.*\])$'
# The ceph task's start of an OSD, with its host, its id and its cluster.
OSD_START = (RUN_ON + r'.*daemon-helper \w+ .*ceph-osd .*-i (\d+) '
             r'2>> /var/log/ceph/([\w-]+)-osd\.\d+\.log$')
NO_COMPATIBLE_MON = r'monc - mon\.(\d+) does not have an addr compatible with me'
NO_MON_AT_ALL = r'monc - cannot establish the active_con with any mon'
OSDS_UP = r'DEBUG:teuthology\.misc:(\d+) of (\d+) OSDs are up$'
WAIT_OSDS_UP = r'in wait_until_osds_up$'
# A line's date and time, as teuthology (2026-12-12T06:22:07.373) or a crimson daemon
# (2026-12-12 06:12:29,962) logs it.
STAMP = r'(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)'

# The OSDThrasher's kill_osd (qa/tasks/ceph_manager.py), with thrashosds'
# ceph_objectstore_tool on (the default), runs the classic ceph-objectstore-tool on the
# store of the OSD it has just killed, --op list-pgs first, and raises if it fails. The
# classic tool reads the OSD superblock as osd_superblock with snap 0 (':0#'), and a
# crimson OSD writes it with CEPH_NOSNAP, so on a crimson OSD, whatever its store, it finds
# none (trackers 84452 and 84441); the daemon watchdog then sees the thrasher fail and barks.
TOOL_RUN = (RUN_ON + r'.*\bceph-objectstore-tool --err-to-stderr .*--data-path '
            r'/var/lib/ceph/osd/([\w-]+)-(\d+) .*--op (\S+)')
TOOL_RAISED = r'(?:^|:)Exception: ceph-objectstore-tool: (.+?) failure with status (\d+)'
NO_SUPERBLOCK = (r'teuthology\.orchestra\.run\.([\w.-]+)\.stderr:'
                 r'Failure to read OSD superblock: (.+)$')
SUPERBLOCK_READ = r'read meta (#-1:\w+:::osd_superblock:0#) \S+ = (-\d+)$'
KILLED = r'tasks\.thrashosds\.thrasher:Killing osd (\d+), '
THRASHER_FAILED = r'daemon_watchdog:OSDThrasher failed'

# ceph_manager's wait_run_admin_socket (qa/tasks/ceph_manager.py) runs a command on a
# daemon's admin socket; while the command fails it logs "waiting on admin_socket for
# osd-0, ['set_recovery_delay', '100000']", sleeps 5 s and runs it again, until it gives up
# with "timed out waiting for admin_socket to appear after osd.0 restart", whatever the
# failure was. The ceph CLI says on stderr why each try failed: "admin_socket: invalid
# command" when the daemon's socket is up and gave its command descriptions, but has no
# such command; "admin_socket: exception getting command descriptions: [Errno 111]
# Connection refused" when the daemon is not up. A crimson OSD lacks some admin socket
# commands of the classic OSD, such as set_recovery_delay (tracker 84452), so a test that
# waits on one of them on a crimson OSD can only give up.
ASOK_WAITING = (r'ceph_manager\.[\w-]+:waiting on admin_socket for (\w+)-(\w+), '
                r'\[(.*)\]\s*$')
ASOK_ANSWER = r'teuthology\.orchestra\.run\.([\w.-]+)\.stderr:admin_socket: (.+?)\s*$'
ASOK_INVALID = r'\.stderr:admin_socket: invalid command\s*$'
# The command line of a try, with its host, the socket and the command.
ASOK_RUN = RUN_ON + r'.* --admin-daemon (\S+) (.+?)\s*$'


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
    """done if an OSD of the daemon watchdog's first report of daemons that died by
    themselves, before the watchdog barked and before the job failed, was a crimson OSD
    that aborted, in its own log, on the pipeline's stage.core == this_shard_id() assert
    in PipelineHandle::enter_maybe_sync; None otherwise. The abort then came before the
    failure, and the thrasher's failure, the bark and the timeout followed from it."""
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
    gave_up = ctx.search('teuthology.log', ADMIN_SOCKET, 'timed out waiting for admin_socket',
                         max_hits=1)
    waited = ''
    if gave_up and gave_up[0].line < fail.line:
        waited = re.search(ADMIN_SOCKET, gave_up[0].text).group(1)
    # The OSD the thrasher waited for, if it is one of them, first.
    for cluster, osd, watched in sorted(first, key=lambda item: item[1] != waited):
        log = osd_log(ctx, cluster, osd)
        if not log:
            continue
        hits = ctx.search(log, PIPELINE_FUNCTION + '|' + PIPELINE_ASSERT,
                          'PipelineHandle::enter_maybe_sync(',
                          'stage.core == seastar::this_shard_id()', max_hits=2)
        function = [h for h in hits if re.search(PIPELINE_FUNCTION, h.text)]
        asserted = [h for h in hits if re.search(PIPELINE_ASSERT, h.text)]
        if not function or not asserted or \
                not 0 <= asserted[0].line - function[0].line <= 3:
            continue
        op = re.search(OP_OF, function[0].text)
        what = f'a {op.group(1)}' if op else 'an op'
        stage = op.group(2) if op else 'its pipeline stage'
        lines = [watched, function[0]]
        if asserted[0].line != function[0].line:
            lines.append(asserted[0])
        if waited == osd:
            lines.append(gave_up[0])
            then = (f'The OSDThrasher, which still counted osd.{osd} as live, then waited for '
                    f'its admin socket until it gave up{at(gave_up[0])}, and the daemon '
                    f'watchdog barked{at(barked[0])}: the job failed on that')
        else:
            then = (f'The daemon watchdog barked{at(barked[0])} and killed every daemon, so '
                    'what the job waited for could only fail')
        lines += [barked[0], fail]
        facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                 'assert_function': 'PipelineHandle::enter_maybe_sync',
                 'assertion': 'stage.core == seastar::this_shard_id()',
                 'source': 'crimson/common/operation.h', 'log': log}
        if op:
            facts['op'] = op.group(1)
            facts['stage'] = op.group(2)
        return done(
            'crimson-pipeline-wrong-core',
            f'osd.{osd} died by itself{at(watched)}: the daemon watchdog reported it failed '
            'without the thrasher stopping it, and its own log shows it aborted on '
            '"Assertion `stage.core == seastar::this_shard_id()\' failed" in '
            f'crimson::PipelineHandle::enter_maybe_sync, {what} entering {stage} on '
            f"another shard than the stage's. {then}",
            *lines,
            key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
            **facts,
        )
    return None


def crimson_time(hit):
    """When a crimson daemon logged hit ("INFO  2026-12-12 07:47:26,529 [shard 0:main]
    ..."), as a match of its hour, minute, second and millisecond; None if it does not
    say."""
    if not hit:
        return None
    return re.search(r'^\w+\s+\d{4}-\d\d-\d\d (\d\d):(\d\d):(\d\d),(\d{3}) ', hit.text)


def crimson_seconds(hit):
    """When a crimson daemon logged hit, in seconds of its day, or None."""
    found = crimson_time(hit)
    if not found:
        return None
    hour, minute, second, milli = (int(part) for part in found.groups())
    return hour * 3600 + minute * 60 + second + milli / 1000


def clock(hit):
    """When a crimson daemon logged hit, for a sentence."""
    found = crimson_time(hit)
    return f' at {found.group(1)}:{found.group(2)}:{found.group(3)}' if found else ''


def day_seconds(hit):
    """When teuthology or a classic daemon logged hit, in seconds of its day, or None."""
    time = when(hit)
    if not time:
        return None
    return time.hour * 3600 + time.minute * 60 + time.second + time.microsecond / 1e6


def boot_lost(ctx, cluster, osd, log, within=5.0):
    """(boot, reset, still, dropped) if osd's own log shows it sent its MOSDBoot (boot, its
    last _send_boot), its mon session reset within seconds after (reset), before the mon
    could take the boot, and it then still logged "now booting" (still, the last such line
    found), without ever being "now active" or crashing; dropped is a mon's line that
    dropped that boot as a stray message, or None. None otherwise."""
    day = 86400
    # _send_boot names the heartbeat messenger at INFO just before it sends the boot.
    boots = ctx.search(log, r'OSD::_send_boot: hb_back_msgr: ',
                       'OSD::_send_boot: hb_back_msgr', max_hits=4)
    if not boots or len(boots) == 4:
        return None
    boot = boots[-1]
    sent = crimson_seconds(boot)
    if sent is None:
        return None
    if ctx.search(log, r'OSD::committed_osd_maps: osd\.' + osd + r': now active',
                  f'osd.{osd}: now active', max_hits=1):
        return None
    # A crash is another cause of an OSD that never came up.
    if ctx.search(log, r"Aborting on shard|Assertion `.*' failed|Got SIGABRT|Got SIGSEGV|"
                  r'Segmentation fault', 'Aborting on shard', 'Assertion `', 'Got SIGABRT',
                  'Got SIGSEGV', 'Segmentation fault', max_hits=1):
        return None
    resets = [h for h in ctx.search(log, r'monc - active conn reset ',
                                    'monc - active conn reset', max_hits=20)
              if h.line > boot.line]
    if not resets:
        return None
    reset = resets[0]
    later = crimson_seconds(reset)
    if later is None or (later - sent) % day > within:
        return None
    booting = [h for h in ctx.search(log, r'OSD::committed_osd_maps: osd\.' + osd +
                                     r': now booting', f'osd.{osd}: now booting', max_hits=12)
               if h.line > reset.line]
    if not booting:
        return None
    dropped = None
    for hit in ctx.search(f'remote/*/log/{cluster}-mon.*.log*',
                          r'dropping stray message osd_boot\(osd\.' + osd + ' ',
                          f'dropping stray message osd_boot(osd.{osd} ', max_hits=2):
        lost = day_seconds(hit)
        if lost is not None and min((lost - sent) % day, (sent - lost) % day) <= within:
            dropped = hit
            break
    return boot, reset, booting[-1], dropped


def crimson_osd_boot_not_resent(ctx):
    """done if a crimson job failed waiting for its OSDs to come up, and an OSD the last
    osd dump before the failure has down sent its MOSDBoot, lost it when its mon session
    reset right after, and stayed booting without sending it again (tracker 84451); None
    otherwise."""
    if 'crimson' not in ctx.job.description:
        return None
    fail = failure(ctx)
    if not fail:
        return None
    frame = [h for h in ctx.search('teuthology.log', r'in wait_until_osds_up\s*$',
                                   'in wait_until_osds_up', max_hits=3)
             if h.line <= fail.line]
    if not frame and 'wait_for_all_osds_up' not in ctx.job.reason:
        return None
    wait = 'wait_until_osds_up' if frame else 'wait_for_all_osds_up'
    # The osd dump the wait read last, the OSDs it has down, the cluster it dumped, and
    # the wait's count of the OSDs up.
    osds_up = r'teuthology\.misc:(\d+) of (\d+) OSDs are up'
    dump_cluster = r'--cluster (\S+) osd dump'
    window = ctx.between(max(1, fail.line - 80), fail.line)
    dumps = [h for h in window if '"osds":[' in h.text]
    if not dumps:
        return None
    down = re.findall(r'\{"osd":(\d+),"uuid":"[^"]*","up":0,', dumps[-1].text)
    if not down:
        return None
    command = [h for h in window
               if h.line < dumps[-1].line and re.search(dump_cluster, h.text)]
    cluster = re.search(dump_cluster, command[-1].text).group(1) if command else 'ceph'
    counted = [h for h in window if re.search(osds_up, h.text)]
    for osd in down[:3]:
        log = osd_log(ctx, cluster, osd)
        if not log:
            continue
        found = boot_lost(ctx, cluster, osd, log)
        if not found:
            continue
        boot, reset, still, dropped = found
        how_many = ''
        if counted:
            up = re.search(osds_up, counted[-1].text)
            how_many = f' ({up.group(1)} of {up.group(2)} OSDs up{at(counted[-1])})'
        lost = ''
        if dropped:
            mon = re.search(r'-(mon\.[\w-]+)\.log', dropped.file)
            lost = (f', and {mon.group(1) if mon else "the mon"} dropped the boot as a stray '
                    f'message{at(dropped)}')
        return done(
            'crimson-osd-boot-not-resent',
            f'{wait} gave up because osd.{osd} never came up{how_many}: the crimson OSD sent '
            f'its MOSDBoot once{clock(boot)}, its mon session reset{clock(reset)} before the '
            f'mon took it{lost}, and it never sent the boot again on its new session: it '
            f'took the new osdmaps and was still "now booting"{clock(still)}. A crimson OSD '
            'does not resend its boot when a mon session reopens, as a classic one does',
            frame[0] if frame else None,
            counted[-1] if counted else None,
            boot,
            reset,
            dropped,
            still,
            fail,
            key='crimson OSD stuck booting: MOSDBoot lost on a mon session reset, never resent',
            daemon=f'osd.{osd}',
            daemon_type='osd',
            cluster=cluster,
            log=log,
        )
    return None


def stamp(hit):
    """'YYYY-MM-DD HH:MM:SS' of the time hit was logged at, or ''."""
    found = re.search(STAMP, hit.text) if hit else None
    return f'{found.group(1)} {found.group(2)}' if found else ''


def crimson_msgr_v1_only(ctx, fail):
    """done if a crimson job's wait for its OSDs to come up (wait_until_osds_up) gave up
    with none of them up, the monmap the ceph task built had only msgr v1 addresses, and
    the first OSD the ceph task started logged in its own log, no later than that last
    count, that no monitor has an address compatible with it and that it could reach none
    (tracker 84452); None otherwise. crimson speaks only msgr2, so such an OSD never
    boots."""
    if 'crimson' not in ctx.job.description:
        return None
    window = ctx.between(max(1, fail.line - 150), fail.line)
    frame = [h for h in window if re.search(WAIT_OSDS_UP, h.text)]
    up = [h for h in window if re.search(OSDS_UP, h.text)]
    if not frame or not up:
        return None
    count = re.search(OSDS_UP, up[-1].text)
    if count.group(1) != '0':
        return None
    mons = ctx.search('teuthology.log', MON_ADDRS, 'Ceph mon addresses: ', max_hits=1)
    if not mons or mons[0].line > up[-1].line:
        return None
    addrs = re.search(MON_ADDRS, mons[0].text).group(1)
    if 'v1:' not in addrs or 'v2:' in addrs:
        return None
    started = ctx.search('teuthology.log', OSD_START, 'ceph-osd', max_hits=1)
    if not started or started[0].line > up[-1].line:
        return None
    host, osd, cluster = re.search(OSD_START, started[0].text).groups()
    log = f'remote/{host}/log/{cluster}-osd.{osd}.log.gz'
    skipped = ctx.search(log, NO_COMPATIBLE_MON, 'does not have an addr compatible with me',
                         max_hits=1)
    lost = ctx.search(log, NO_MON_AT_ALL, 'cannot establish the active_con with any mon',
                      max_hits=1)
    if not skipped or not lost:
        return None
    began, counted = stamp(lost[0]), stamp(up[-1])
    if began and counted and began > counted:
        return None
    mon = re.search(NO_COMPATIBLE_MON, skipped[0].text).group(1)
    since = f' from {began[11:]} on' if began else ''
    total = count.group(2)
    return done(
        'crimson-msgr-v1-only',
        f'no crimson OSD could reach a monitor: the monmap the ceph task built{at(mons[0])} '
        f'has only msgr v1 addresses ({short(addrs, 120)}), and crimson speaks only msgr2. '
        f'osd.{osd}\'s own log says "mon.{mon} does not have an addr compatible with me" '
        f'for each monitor and "cannot establish the active_con with any mon"{since}, and '
        f'it kept hunting, so no OSD ever booted: 0 of {total} were up{at(up[-1])} when '
        'wait_until_osds_up gave up',
        mons[0], started[0], skipped[0], lost[0], up[-1], frame[0], fail,
        key='crimson OSD: monmap has only msgr v1 addresses, no monitor compatible, no OSD up',
        mon_addrs='v1-only', osd_type='crimson', daemon=f'osd.{osd}', log=log,
    )


def crimson_classic_objectstore_tool(ctx, fail):
    """done if, in a crimson job, the OSDThrasher's kill_osd ran the classic
    ceph-objectstore-tool on the store of an OSD it had stopped, the tool then said, on
    that host, that it could not read the OSD's superblock, kill_osd raised on it, and the
    daemon watchdog saw the OSDThrasher fail and barked, all no later than the failure,
    with no daemon the watchdog reported dead by itself before (trackers 84452 and 84441);
    None otherwise. The classic tool cannot read any crimson OSD's superblock."""
    if 'crimson' not in ctx.job.description:
        return None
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
    host, cluster, osd, op = re.search(TOOL_RUN, run.text).groups()
    if re.search(NO_SUPERBLOCK, unread[0].text).group(1) != host:
        return None
    # A daemon that died by itself first, such as a crimson OSD that aborted, is the cause.
    died = ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=1)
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
    killed = [h for h in ctx.search('teuthology.log', KILLED, 'thrasher:Killing osd ',
                                    max_hits=3)
              if h.line < run.line and re.search(KILLED, h.text).group(1) == osd]
    meta = [h for h in ctx.search('teuthology.log', SUPERBLOCK_READ, 'osd_superblock:0# ',
                                  max_hits=2)
            if run.line < h.line <= unread[0].line]
    what, status = re.search(TOOL_RAISED, raised[0].text).groups()
    error = re.search(NO_SUPERBLOCK, unread[0].text).group(2)
    looked = ''
    if meta:
        wanted, code = re.search(SUPERBLOCK_READ, meta[0].text).groups()
        looked = f' (it read {wanted} and got {code})'
    stopped = f' killed osd.{osd}{at(killed[-1])} and' if killed else ''
    return done(
        'crimson-classic-objectstore-tool',
        f'the OSDThrasher{stopped} ran the classic ceph-objectstore-tool --op {op} on the '
        f'store of osd.{osd}{at(run)}, as its kill_osd does with each OSD it stops. osd.{osd} '
        'is a crimson OSD, and the tool could not read its superblock: "Failure to read OSD '
        f'superblock: {error}"{at(unread[0])}{looked}. The classic tool looks for the '
        'superblock with snap 0, and a crimson OSD writes it with CEPH_NOSNAP, so it fails '
        f'on every crimson OSD. kill_osd raised "ceph-objectstore-tool: {what} failure with '
        f'status {status}", and the daemon watchdog saw the OSDThrasher fail{at(gave_up[0])} '
        'and barked, killing every daemon, so the job could only fail',
        killed[-1] if killed else None, run, meta[0] if meta else None, unread[0],
        raised[0], gave_up[0], barked[0], fail,
        key='crimson OSD: the thrasher ran the classic ceph-objectstore-tool, which cannot '
            'read its superblock',
        osd_type='crimson', daemon=f'osd.{osd}', daemon_type='osd', cluster=cluster,
        tool='ceph-objectstore-tool', tool_op=op, thrasher_failure='kill_osd',
        tool_error='Failure to read OSD superblock',
    )


def crimson_admin_socket_invalid_command(ctx, fail):
    """done if, in a crimson job, ceph_manager's wait_run_admin_socket gave up on an OSD
    ("timed out waiting for admin_socket to appear after osd.N restart") no later than the
    failure, and the ceph CLI, on the host that ran the command, answered "admin_socket:
    invalid command" to the first try of the command it waited on, to the last, and to
    every try between: the OSD's socket was up and has no such command (tracker 84452);
    None otherwise. An OSD that was down answers "Connection refused" instead, and is not
    placed here."""
    if 'crimson' not in ctx.job.description:
        return None
    gave_up = [h for h in ctx.search('teuthology.log', ADMIN_SOCKET,
                                     'timed out waiting for admin_socket', max_hits=1)
               if h.line <= fail.line]
    if not gave_up:
        return None
    osd = re.search(ADMIN_SOCKET, gave_up[0].text).group(1)
    # The last tries: the last wait the manager logged, and the CLI's answer after it.
    window = ctx.between(max(1, gave_up[0].line - 60), gave_up[0].line)
    waits = [h for h in window if re.search(ASOK_WAITING, h.text)]
    answers = [h for h in window if re.search(ASOK_ANSWER, h.text)]
    if not waits or not answers or answers[-1].line < waits[-1].line or \
            not re.search(ASOK_INVALID, answers[-1].text):
        return None
    kind, who, args = re.search(ASOK_WAITING, waits[-1].text).groups()
    words = re.findall(r"'([^']*)'", args)
    if kind != 'osd' or who != osd or not words:
        return None
    # The first try of the same command: its command line, and the CLI's answer to it.
    waited = f'waiting on admin_socket for {kind}-{who}, [{args}]'
    tries = [h for h in ctx.search('teuthology.log', re.escape(waited), waited, max_hits=1)
             if h.line < gave_up[0].line]
    if not tries:
        return None
    start = ctx.between(max(1, tries[0].line - 30), tries[0].line)
    socket = f'-{kind}.{who}.asok'
    runs = []
    for hit in start:
        run = re.search(ASOK_RUN, hit.text)
        if run and run.group(2).endswith(socket) and run.group(3).split()[:1] == words[:1]:
            runs.append(hit)
    if not runs:
        return None
    host, path, command = re.search(ASOK_RUN, runs[-1].text).groups()
    first = [h for h in start if runs[-1].line < h.line and re.search(ASOK_ANSWER, h.text)]
    if not first or not re.search(ASOK_INVALID, first[0].text):
        return None
    # Every answer from the first try to the give-up, on that host, says the same.
    said = [h for h in ctx.between(first[0].line, gave_up[0].line)
            if re.search(ASOK_ANSWER, h.text)
            and re.search(ASOK_ANSWER, h.text).group(1) == host]
    if not said or said[-1].line != answers[-1].line or \
            any(not re.search(ASOK_INVALID, h.text) for h in said):
        return None
    task = ctx.facts.get('task', '')
    test = f'the {task} task' if task else 'the test'
    return done(
        'crimson-admin-socket-invalid-command',
        f'{test} ran "{command}" on osd.{who}\'s admin socket ({path}){at(runs[-1])}, and '
        f'the ceph CLI answered "admin_socket: invalid command"{at(first[0])}: the socket was '
        f'up and gave its list of commands, and {words[0]} is not on it. osd.{who} is a '
        f'crimson OSD, which lacks this command of the classic OSD. ceph_manager\'s '
        'wait_run_admin_socket takes any failed try for a socket that is not up yet, so it '
        f'tried {len(said)} times, each answered the same, the last{at(answers[-1])}, then '
        'gave up with the misleading "timed out waiting for admin_socket to appear after '
        f'osd.{who} restart"{at(gave_up[0])}',
        runs[-1], first[0], waits[-1], answers[-1], gave_up[0],
        key=f'crimson OSD admin socket: {words[0]} is an invalid command',
        osd_type='crimson', daemon=f'osd.{who}', daemon_type='osd', asok_command=words[0],
        asok_error='invalid command',
    )


@node('timeout/unexplained', 'Why did the wait not finish?')
def timeout_unexplained(ctx):
    failed = ctx.search(
        'teuthology.log',
        r'AssertionError: wait_for_recovery: failed before timeout expired',
        'wait_for_recovery: failed before timeout expired',
    )
    barked = ctx.search(
        'teuthology.log',
        r'daemon_watchdog:OSDThrasher failed',
        'OSDThrasher failed',
    )
    if failed and barked:
        return done(
            'thrasher-wait-for-recovery-failed',
            f'the OSDThrasher gave up in wait_for_recovery{at(failed[0])} and the daemon '
            f'watchdog killed the daemons{at(barked[0])}, so the task waiting on the workload '
            'could only time out',
            failed[0],
            barked[0],
            key='wait_for_recovery failed, watchdog killed daemons, then a wait timed out',
            wait='wait_for_recovery',
        )
    frame = ctx.search('teuthology.log', r'in test_pool_min_size$', 'in test_pool_min_size')
    waited = ctx.search('teuthology.log',
                        r"MaxWhileTries: 'check for active or peered' reached maximum tries",
                        "'check for active or peered'")
    if frame and waited:
        window = ctx.between(max(1, waited[0].line - 400), waited[0].line)
        stuck = [h for h in window if re.search(r'PG \S+ is not active or peered', h.text)]
        pg = state = ''
        if stuck:
            pg = re.search(r'PG (\S+) is not active or peered', stuck[-1].text).group(1)
            stats = [h for h in window if h.line == stuck[-1].line + 1]
            found = re.search(r"'state': '([^']*)'" , stats[0].text) if stats else None
            state = found.group(1) if found else ''
        facts = {'thrasher_failure': 'test_pool_min_size'}
        if state:
            facts['pg_state'] = state
        what = f'PG {pg} stayed {state}' if pg and state else 'PGs stayed neither active nor peered'
        return done(
            'thrasher-min-size-pgs-not-active',
            f'the OSDThrasher failed in test_pool_min_size{at(waited[0])}: after it killed '
            f"OSDs of a PG's acting set, {what} through every check, so the daemon "
            'watchdog killed all daemons and the waiting task could only time out',
            frame[0],
            waited[0],
            stuck[-1] if stuck else None,
            barked[0] if barked else None,
            key='OSDThrasher test_pool_min_size: PGs not active or peered',
            **facts,
        )
    value_error = ctx.search(
        'teuthology.log',
        r'ValueError: list\.remove\(x\): x not in list',
        'list.remove(x): x not in list',
    )
    if frame and value_error:
        return done(
            'thrasher-min-size-list-remove',
            f"the OSDThrasher's test_pool_min_size tried to kill an OSD that was already "
            f'dead{at(value_error[0])}: live_osds.remove raised ValueError because the OSD '
            'was not in live_osds, so the daemon watchdog barked',
            frame[0],
            value_error[0],
            barked[0] if barked else None,
            key='OSDThrasher test_pool_min_size: kill_osd ValueError list.remove',
            thrasher_failure='test_pool_min_size',
        )
    placed = ctx.search(
        'teuthology.log',
        r'Failed while placing \S+ on \S+: .*(?:unexpected HTTP status: 50\d|TLS handshake timeout)',
        'Failed while placing',
    )
    health = ctx.search(
        'teuthology.log',
        r'Health check failed: Failed to place \d+ daemon\(s\) \(CEPHADM_DAEMON_PLACE_FAIL\)',
        'CEPHADM_DAEMON_PLACE_FAIL',
    )
    if placed and health:
        daemon = re.search(r'Failed while placing (\S+) on', placed[0].text).group(1)
        return done(
            'registry-pull-failed',
            f'cephadm could not place {daemon}{at(placed[0])} because the container registry '
            'refused its image pull (a 5xx or TLS timeout from quay.io), so the daemon '
            'never started and the wait for it could only time out',
            placed[0],
            health[0],
            key='cephadm: daemon placement failed, container registry error',
            error='registry-pull-failed',
        )
    waiting_osds = ctx.search(
        'teuthology.log',
        r'tasks\.cephadm:Waiting for \d+ OSDs to come up\.\.\.',
        'OSDs to come up',
    )
    frame_osds = ctx.search('teuthology.log', r'in ceph_osds', 'in ceph_osds')
    if waiting_osds and frame_osds:
        m = re.search(r'Waiting for (\d+) OSDs', waiting_osds[0].text)
        n = m.group(1) if m else '?'
        return done(
            'osds-not-deployed',
            f'the cephadm task waited for {n} OSDs to come up in ceph_osds{at(waiting_osds[0])} '
            f'but not all devices became OSDs in time, so the wait timed out{at(frame_osds[0])}',
            waiting_osds[0],
            frame_osds[0],
            key='cephadm ceph_osds: OSDs did not all deploy in time',
        )
    host_timeout = ctx.search(
        'teuthology.log',
        r'tasks\.cephadm:Hit timeout while adding host \S+: reached maximum tries',
        'Hit timeout while adding host',
    )
    host_config_key = ctx.search(
        'teuthology.log',
        r'Host got config-key entry: False',
        'Host got config-key entry: False',
    )
    if host_timeout and host_config_key:
        m = re.search(r'adding host (\S+):', host_timeout[0].text)
        host = m.group(1) if m else 'a host'
        return done(
            'host-config-key-missing',
            f'cephadm timed out waiting for {host} to get a config-key entry{at(host_timeout[0])}: '
            f'the host appeared in ceph orch host ls and in the inventory but its per-host '
            f'config-key entry was never written, so ceph_bootstrap raised MaxWhileTries',
            host_timeout[0],
            host_config_key[0],
            key='cephadm ceph_bootstrap: host config-key entry missing after orch host add',
        )
    clean_frame = ctx.search('teuthology.log', r'in test_map_discontinuity$',
                             'in test_map_discontinuity')
    clean_failed = ctx.search(
        'teuthology.log',
        r'AssertionError: wait_for_clean: failed before timeout expired',
        'wait_for_clean: failed before timeout expired',
    )
    down_pgs = ctx.search(
        'teuthology.log',
        r"'pgid': '[^']+'.*'state': 'down[^']*'",
        "'state': 'down",
    )
    if clean_frame and clean_failed and down_pgs:
        pg = re.search(r"'pgid': '([^']+)'", down_pgs[0].text).group(1)
        state = re.search(r"'state': '(down[^']*)'", down_pgs[0].text).group(1)
        return done(
            'thrasher-wait-for-clean-pg-down',
            f'the OSDThrasher gave up in wait_for_clean{at(clean_failed[0])}, in '
            f'test_map_discontinuity{at(clean_frame[0])}: after it killed an OSD, PG {pg} '
            f'stayed {state}{at(down_pgs[0])} until the timeout ran out, so the daemon '
            'watchdog barked',
            clean_frame[0],
            clean_failed[0],
            down_pgs[0],
            barked[0] if barked else None,
            key='OSDThrasher test_map_discontinuity: wait_for_clean, PG down',
            wait='wait_for_clean',
            thrasher_failure='test_map_discontinuity',
            pg_state=state,
        )
    spawn = ctx.search(
        'teuthology.log',
        r'systemd\[1\]: \S+@(osd\.\d+)\.service: Failed to spawn executor: Device or resource busy',
        'Failed to spawn executor: Device or resource busy',
    )
    start_failed = ctx.search(
        'teuthology.log',
        r"CommandFailedError: Command failed on \S+ with status 1: 'sudo systemctl start \S+@osd\.\d+'",
        'sudo systemctl start',
    )
    if spawn and start_failed and barked:
        who = re.search(r'@(osd\.\d+)\.service', spawn[0].text).group(1)
        return done(
            'osd-revive-systemd-spawn-failed',
            f'the OSDThrasher could not revive {who}{at(start_failed[0])}: systemd failed to '
            f'spawn its unit with "Device or resource busy"{at(spawn[0])}, so the thrasher '
            f'failed, the daemon watchdog killed all daemons{at(barked[0])} and the task '
            'waiting on the workload could only time out',
            spawn[0],
            start_failed[0],
            barked[0],
            key='OSD revive: systemctl start failed, systemd failed to spawn executor, device busy',
            systemd_error='Failed to spawn executor: Device or resource busy',
        )
    # A crimson OSD died by itself first, on the pipeline's wrong-core assert, which only its
    # own log has: the thrasher's failure, the bark and the timeout all followed from it.
    found = crimson_pipeline_wrong_core(ctx)
    if found:
        return found
    # A crimson OSD lost its only boot to a mon session reset and stayed booting, so the
    # wait for the OSDs to come up gave up; only the OSD's own log shows it.
    found = crimson_osd_boot_not_resent(ctx)
    if found:
        return found
    # A crimson job whose OSDs could reach no monitor, the monmap having only msgr v1
    # addresses: none of them booted, and the wait for them to come up gave up.
    fail = failure(ctx)
    found = crimson_msgr_v1_only(ctx, fail) if fail else None
    if found:
        return found
    # A crimson job whose OSDThrasher ran the classic ceph-objectstore-tool on a crimson
    # OSD it had killed: the tool could not read the superblock, and the watchdog barked.
    found = crimson_classic_objectstore_tool(ctx, fail) if fail else None
    if found:
        return found
    # A crimson job that waited on an admin socket command the crimson OSD does not have:
    # every try was answered "invalid command", until the wait gave up.
    found = crimson_admin_socket_invalid_command(ctx, fail) if fail else None
    if found:
        return found
    return unknown('none of the failures this node knows')
# learned: 2026-10-30 bob-analyst, from jayaprakash-2026-06-19_10:43:50-rados-wip-jaya-bs-testing-18-06-2026-distro-default-trial/300531, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-11 by hand: the mons-not-in-monmap branch, learned from PR #73106's failure under test, taken out: a PR under test teaches the tree nothing
# learned: 2026-12-01 bob-analyst, from skanta-2026-11-22_04:11:52-rados-wip-bharath29-testing-20261121.045602-main-distro-default-trial/780881, as the RADOS wiki reviewers, via qa_triage (bob-analyst) said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844859, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845172, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844989, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844685, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844751, as Claude Code for aainscow, as the reviewer said
