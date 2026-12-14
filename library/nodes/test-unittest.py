import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'skanta-2026-10-12_23:32:34-rados-wip-bharath20-testing-20261012.132505-main-distro-default-trial/631092': 'test/unittest/dashboard-port-reset',
    'skanta-2026-10-17_23:23:20-rados-wip-bharath4-testing-20261016.224944-main-distro-default-trial/650737': 'test/unittest/disable-stretch-mode-replay',
    'jayaprakash-2026-03-06_10:20:34-rados-wip-jaya-bs-testing-06-03-2025-distro-default-trial/90378': 'test/unittest/dashboard-port-reset',
    'skanta-2026-06-08_15:58:51-rados-wip-bharath21-testing-2026-06-05-2111-tentacle-distro-default-trial/278298': 'test/unittest/health-history-timeout',
    'mattywilliams-2026-12-11_09:26:22-fs-main-distro-default-trial/842299': 'test/unittest/cephfs-meta-injection-not-found',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845281': 'test/unittest/crimson-mon-hunt-stuck-on-down-mon',
}

# revive_osd's wait for a restarted OSD's admin socket, which ran out.
ASOK_TIMEOUT = re.compile(r'timed out waiting for admin_socket to appear after (osd\.\d+) restart')
# A crimson OSD fetches its config from the monitors ("populating config from monitor") with a
# temporary mon client before it opens its admin socket. These are that client's lines: a hunt
# for a monitor, a monitor of its map it skips as having no address it can use, one it connects
# to, the monitor refusing it, and its messenger retrying that monitor at its longest backoff.
CONFIG_FETCH = r'\] osd - populating config from monitor'
HUNT = re.compile(r'\] monc - reopen_session to mon\.-1')
SKIPPED = re.compile(r'\] monc - (mon\.\d+) does not have an addr compatible with me')
TRIED = re.compile(r'\] monc - connecting to (mon\.\d+)')
REFUSED = re.compile(r'\(temp_mon_client\) - >> mon\.\? (v2:\S+?)/\d+\] protocol CONNECTING '
                     r'execute_connecting fault.*Connection refused')
STUCK = re.compile(r'\(temp_mon_client\) - >> mon\.\? (v2:\S+?)/\d+\] waiting 15 seconds')
# When a line was logged: in a crimson daemon's own log, and in teuthology.log.
CRIMSON_TIME = re.compile(r'(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+')
TEUTHOLOGY_TIME = re.compile(r'^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)')
# How many lines after the last config fetch are read for its mon hunt.
HUNT_LINES = 2000


def stamp(hit, pattern):
    """When hit was logged, as 'YYYY-MM-DD HH:MM:SS', by pattern; '' if it does not say."""
    found = pattern.search(hit.text) if hit else None
    return f'{found.group(1)} {found.group(2)}' if found else ''


def clock(hit):
    """When a crimson daemon logged hit, for a sentence."""
    found = CRIMSON_TIME.search(hit.text) if hit else None
    return f' at {found.group(2)}' if found else ''


def crimson_mon_hunt_stuck(ctx, who):
    """done if who, an OSD the test restarted, is a crimson OSD that never opened its admin
    socket because the mon client of its config fetch kept retrying one monitor that refused
    it, until after the test gave up; None otherwise."""
    gave_up = ctx.search('teuthology.log',
                         re.escape(f'timed out waiting for admin_socket to appear after {who} restart'),
                         'timed out waiting for admin_socket', max_hits=1)
    log = f'remote/*/log/ceph-{who}.log.gz'
    fetches = ctx.search(log, CONFIG_FETCH, 'populating config from monitor',
                         max_hits=50) if gave_up else []
    if not fetches:
        return None
    last = fetches[-1]
    stuck = [h for h in ctx.search(log, STUCK.pattern, 'waiting 15 seconds', max_hits=200)
             if h.file == last.file and h.line > last.line]
    # Still retrying when the test gave up waiting for the admin socket.
    if not stuck or stamp(stuck[-1], CRIMSON_TIME) < stamp(gave_up[0], TEUTHOLOGY_TIME):
        return None
    mon = STUCK.search(stuck[-1].text).group(1)
    window = ctx.between(last.line, min(stuck[0].line, last.line + HUNT_LINES), last.file)
    hunts = [h for h in window if HUNT.search(h.text)]
    if not hunts:
        return None
    hunt = hunts[-1]
    after = [h for h in window if h.line >= hunt.line]
    skipped = [h for h in after if SKIPPED.search(h.text)]
    tried = [h for h in after if TRIED.search(h.text)]
    refused = [h for h in after
               if REFUSED.search(h.text) and REFUSED.search(h.text).group(1) == mon]
    if not tried or not refused:
        return None
    names = ' and '.join(SKIPPED.search(h.text).group(1) for h in skipped)
    picked = ' and '.join(TRIED.search(h.text).group(1) for h in tried)
    skip = f' skipped {names} of its map, which had no address it could use, and' if skipped else ''
    until = stamp(stuck[-1], CRIMSON_TIME)[11:]
    return done('crimson-mon-hunt-stuck-on-down-mon',
                f'{who}, a crimson OSD, never opened its admin socket after the test restarted it: '
                'a crimson OSD fetches its config from the monitors before it opens the socket, '
                f'and the mon hunt of its last config fetch{clock(hunt)}{skip} connected only to '
                f'{picked}, {mon}, which refused the connection{clock(refused[0])} (that monitor '
                f'was down); its temp_mon_client kept retrying {mon} every 15 seconds until '
                f'{until} and never tried another monitor, so the test gave up waiting'
                f'{at(gave_up[0])}',
                gave_up[0], hunt, *skipped, *tried, refused[0], stuck[0], stuck[-1],
                key='crimson OSD temp_mon_client stuck retrying one refused monitor: admin socket '
                    'never opened after restart',
                daemon=who, mon_addr=mon)


@node('test/unittest', 'Why did the test fail?')
def test_unittest(ctx):
    test = ctx.facts.get('test', '')
    if test == 'tasks.cephfs.test_meta_injection.TestMetaInjection.test_meta_injection':
        not_found = ctx.search('teuthology.log',
                               r'cephfs-meta-injection: command not found',
                               'cephfs-meta-injection: command not found', max_hits=1)
        if not_found:
            return done('cephfs-meta-injection-not-found',
                        f'{test} failed because cephfs-meta-injection was not found'
                        f'{at(not_found[0])}: the tool is not packaged or installed in the test environment',
                        not_found[0],
                        key='cephfs-meta-injection: command not found')
    if test == 'tasks.mgr.test_insights.TestInsights.test_health_history':
        timeout_assert = ctx.search('teuthology.log',
                                    r'AssertionError: datetime\.datetime\(.*\) not greater than datetime\.datetime',
                                    'not greater than datetime.datetime', max_hits=1)
        if timeout_assert:
            return done('health-history-timeout',
                        f'{test} timed out waiting for the insights health history to update: '
                        f'the mgr took more than 15 seconds to reflect the synthetic health check'
                        f'{at(timeout_assert[0])}',
                        timeout_assert[0],
                        key='test_health_history: datetime not greater than 15-second deadline')
    if test.startswith('tasks.mgr.dashboard.') and 'Connection refused' in ctx.facts.get('error', ''):
        refused = ctx.search('teuthology.log',
                             r"HTTPSConnectionPool\(host='[^']+', port=77\d\d\): Max retries exceeded with url: /api/mgr/",
                             'Max retries exceeded', max_hits=1)
        missing = ctx.search('remote/*/log/ceph-mgr.*.log.gz',
                             r'get_typed_config \S* ?\[\w+/\]ssl_server_port not found|ceph_get_module_option \[\w+/\]ssl_server_port not found',
                             'ssl_server_port not found', max_hits=1)
        if refused and missing:
            mgr = re.search(r'ceph-(mgr\.\w+)\.log', missing[0].file)
            who = mgr.group(1) if mgr else 'a mgr'
            return done('dashboard-port-reset',
                        f'{test} was refused on its assigned dashboard port: the test framework\'s '
                        f'"config reset" deleted the per-mgr ssl_server_port keys, and after the mgrs '
                        f'respawned {who} found no ssl_server_port{at(missing[0])} and started the '
                        'dashboard on the default port 8443',
                        refused[0], missing[0],
                        key='dashboard restarted on default port 8443 after config reset removed ssl_server_port')
        if refused:
            port8443 = ctx.search('teuthology.log',
                                  r'Port 8443 not free on',
                                  'Port 8443 not free', max_hits=1)
            if port8443:
                return done('dashboard-port-reset',
                            f'{test} was refused on its assigned dashboard port: the test framework\'s '
                            '"config reset" deleted the per-mgr ssl_server_port keys, and after the mgrs '
                            f'respawned a mgr found port 8443 not free{at(port8443[0])} and started '
                            'the dashboard on the default port 8443 instead of the assigned port',
                            refused[0], port8443[0],
                            key='dashboard restarted on default port 8443 after config reset removed ssl_server_port')
    if test == 'tasks.stretch_mode_disable_enable.TestStretchMode.test_disable_stretch_mode':
        already_disabled = ctx.search('teuthology.log',
                                      r'Error EINVAL: stretch mode is already disabled',
                                      'stretch mode is already disabled', max_hits=1)
        if already_disabled:
            return done('disable-stretch-mode-replay',
                        'disable_stretch_mode returned EINVAL "stretch mode is already disabled" '
                        'instead of 0: the monitor committed the stretch-mode change but the '
                        'Paxos reply was lost; on retry the handler checks pending_map '
                        'and returns EINVAL instead of 0',
                        already_disabled[0],
                        key='disable_stretch_mode: EINVAL stretch mode is already disabled on replay')
    asok_timeout = ASOK_TIMEOUT.search(ctx.facts.get('error', ''))
    if asok_timeout:
        stuck = crimson_mon_hunt_stuck(ctx, asok_timeout.group(1))
        if stuck:
            return stuck
    return unknown('none of the failures this node knows')
# learned: 2026-10-30 bob-analyst, from skanta-2026-06-08_15:58:51-rados-wip-bharath21-testing-2026-06-05-2111-tentacle-distro-default-trial/278298, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-11 Bob, from mattywilliams-2026-12-11_09:26:22-fs-main-distro-default-trial/842299, as a reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845281, as Claude Code for aainscow, as the reviewer said
