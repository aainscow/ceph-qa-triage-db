import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, failure

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'skanta-2026-09-30_21:49:09-rados-wip-bharath8-testing-20260930.133801-main-distro-default-trial/597283': 'command/unexplained/cbt-perf-keyerror-pid',
    'skanta-2026-09-30_04:36:41-rados-wip-bharath14-testing-20260930.003013-main-distro-default-trial/593732': 'command/unexplained/radosbench-undersized-peered',
    'yuriw-2026-10-22_20:33:51-rados-wip-yuri12-testing-20261022.154156-squid-distro-default-trial/668927': 'command/unexplained/crush-location-json-mismatch',
    'pdonnell-2026-08-27_01:45:31-rados-wip-pdonnell-testing-20260826.223123-squid-distro-default-trial/518577': 'command/unexplained/not-found',
    'rkachach-2026-06-27_08:00:42-orch:cephadm-wip-rkachach-testing-3-2026-06-26-1442-distro-default-trial/319284': 'command/unexplained/download-cephadm-failed',
    'skanta-2026-04-09_03:57:47-rados-wip-bharath16-testing-2026-04-08-1405-distro-default-trial/141085': 'command/unexplained/git-clone-ci-dns-fallback-missing-tree',
    'nmordech-2026-06-03_18:29:30-rados-wip-bharath2-testing-2026-06-03-0438-distro-default-trial/260829': 'command/unexplained/git-clone-ci-dns-fallback-missing-tree',
    'skanta-2026-06-02_04:58:02-rados-wip-bharath3-testing-2026-06-02-0837-distro-default-trial/253529': 'command/unexplained/git-clone-dns-both-failed',
    'lflores-2026-01-21_20:56:39-rados-main-distro-default-trial/11956': 'command/unexplained/prometheus-module-inactive',
    'nmordech-2026-01-25_11:10:14-rados-wip-rocky10-branch-of-the-day-2026-01-23-1769128778-distro-default-trial/17059': 'command/unexplained/prometheus-module-inactive',
    'nmordech-2026-01-28_16:11:20-rados-wip-rocky10-branch-of-the-day-2026-01-23-1769128778-distro-default-trial/23326': 'command/unexplained/prometheus-module-inactive',
    'nmordech-2026-01-28_16:11:20-rados-wip-rocky10-branch-of-the-day-2026-01-23-1769128778-distro-default-trial/23463': 'command/unexplained/prometheus-module-inactive',
    'nmordech-2026-02-04_08:13:49-rados-wip-rocky10-branch-of-the-day-2026-02-03-1770151121-distro-default-trial/33967': 'command/unexplained/prometheus-module-inactive',
    'yaarit-2026-02-05_03:52:11-rados-wip-rocky10-branch-of-the-day-2026-02-03-1770151121-distro-default-trial/35766': 'command/unexplained/prometheus-module-inactive',
    'yaarit-2026-02-05_03:52:11-rados-wip-rocky10-branch-of-the-day-2026-02-03-1770151121-distro-default-trial/35903': 'command/unexplained/prometheus-module-inactive',
    'lflores-2026-04-10_20:57:58-orch:cephadm:upgrade-tentacle-distro-default-trial/144426': 'command/unexplained/mgr-modules-not-loaded-upgrade-status',
    'skanta-2026-04-21_10:56:08-rados-wip-bharath2-testing-2026-04-21-1241-distro-default-trial/165899': 'command/unexplained/registry-pull-failed',
    'skanta-2026-11-04_05:01:14-rados-wip-bharath30-testing-20261103.033156-main-distro-default-trial/709752': 'command/unexplained/host-rm-crush-bucket-not-empty',
    # osd_type/crimson rados/verify validater/valgrind: every OSD ran ceph-osd-crimson under
    # valgrind memcheck and aborted 0.1 s after start, inside crimson's own malloc during
    # _dl_init; the ceph task failed on osd.0's exit while it waited for the OSDs.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845314': 'command/unexplained/crimson-osd-under-valgrind',
    # osd_type/crimson rados/basic tasks/scrub_test: the test turned on the OSDs' objectstore
    # FUSE mount with injectargs, but crimson has no FuseStore, so find_victim_object's
    # 'ls /var/lib/ceph/osd/ceph-3/fuse/2.2_head/all' found no such directory (status 2).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844700': 'command/unexplained/crimson-no-objectstore-fuse',
}

# An OSD that the ceph task ran under valgrind, as the failure reason gives its command
# line: valgrind with its XML report (group 1, such as osd.0; group 2, the OSD's id), then
# ceph-osd and the file its stderr goes to (group 3, such as ceph-osd.0).
VALGRIND_OSD = re.compile(r'\bvalgrind\b.*--xml-file=/var/log/ceph/valgrind/([\w.-]*osd\.(\d+))'
                          r'\.log\b.*\bceph-osd\b.*2>> /var/log/ceph/([\w.-]*osd\.\d+)\.log')
# The ceph task's switch of ceph-osd to the crimson binary (osd_type/crimson).
CRIMSON_BINARY = r'INFO:tasks\.ceph:select_osd_binary: switching ceph-osd to (\S*ceph-osd-crimson)'
# daemon-helper's last word, in a daemon's own log, when a signal killed the daemon.
HELPER_SIGNAL = r'daemon-helper: command crashed with signal (\d+)'
# The tags of valgrind's XML report that a fatal signal's stack is read by.
VG_TAG = re.compile(r'<(obj|fn|signame)>([^<]*)</\1>')
# The memory allocator's entry points, as valgrind names a frame's function.
ALLOCATOR = re.compile(r'^(malloc|calloc|realloc|free|memalign|posix_memalign|aligned_alloc|'
                       r'operator new(\[\])?|operator delete(\[\])?)$')

# A path under an OSD's objectstore FUSE mount, <osd data>/fuse, as a failed command names
# it (group 1, the path; group 2, the OSD's id): where the classic OSD's FuseStore mounts
# its store when osd_objectstore_fuse is set.
FUSE_PATH = re.compile(r"(/var/lib/ceph/osd/[^/\s'\"]+-(\d+)/fuse(?:/[^\s'\"]*)?)")
# The ceph task's mon setting that makes every new pool a crimson pool (osd_type/crimson).
CRIMSON_POOLS = r'INFO:tasks\.ceph:\[mon\] osd pool default crimson = True'
# A line that turns the OSDs' objectstore FUSE mount on: injectargs, ceph config set, or a
# conf setting.
FUSE_ON = (r'injectargs\b.*--osd[-_]objectstore[-_]fuse\b|'
           r'config set \S+ osd[-_]objectstore[-_]fuse (?:[Tt]rue|1)\b|'
           r'osd[ _]objectstore[ _]fuse\W+(?:[Tt]rue|1)\b')


def crimson_osd_under_valgrind(ctx):
    """done if the failed command is an OSD that the ceph task ran under valgrind, valgrind's
    report of that OSD has a fatal signal whose stack has an allocator function in the
    crimson binary (ceph-osd-crimson), and the OSD's own log has daemon-helper's 'command
    crashed with signal' line (tracker 84452, item valgrind); None otherwise. crimson's
    allocator is built into its binary, where valgrind does not replace it, and it fails as
    it initialises under valgrind, so the OSD dies as it starts."""
    found = VALGRIND_OSD.search(ctx.job.reason)
    host = ctx.facts.get('host', '')
    if not found or not host:
        return None
    report, osd, own = found.groups()
    fatal = ctx.search(f'remote/{host}/log/valgrind/{report}.log*', r'<fatal_signal>',
                       '<fatal_signal>', max_hits=1)
    if not fatal:
        return None
    signame, obj, lines = '', '', {}
    for hit in ctx.between(fatal[0].line, fatal[0].line + 600, fatal[0].file):
        if '</fatal_signal>' in hit.text:
            break
        if '<frame>' in hit.text:
            obj = ''
        tag = VG_TAG.search(hit.text)
        if not tag:
            continue
        name, value = tag.groups()
        if name == 'signame' and not signame:
            signame = value
            lines['signal'] = hit
        elif name == 'obj':
            obj = value
            if value.endswith('/ceph-osd-crimson') and 'crimson' not in lines:
                lines['crimson'] = hit
        elif name == 'fn':
            if ALLOCATOR.match(value) and obj.endswith('/ceph-osd-crimson') and \
                    'allocator' not in lines:
                lines['allocator'] = hit
            if value == '_dl_init' and 'init' not in lines:
                lines['init'] = hit
    if not signame or 'allocator' not in lines:
        return None
    crashed = ctx.search(f'remote/{host}/log/{own}.log*', HELPER_SIGNAL,
                         'command crashed with signal', max_hits=1)
    if not crashed:
        return None
    switched = ctx.search('teuthology.log', CRIMSON_BINARY,
                          'select_osd_binary: switching ceph-osd to', max_hits=1)
    unseen = ctx.search(fatal[0].file, r'<allocs>0</allocs>', '<allocs>0</allocs>', max_hits=1)
    allocator = VG_TAG.search(lines['allocator'].text).group(2)
    number = re.search(HELPER_SIGNAL, crashed[0].text).group(1)
    how = ''
    if switched:
        binary = re.search(CRIMSON_BINARY, switched[0].text).group(1)
        how = f' (the ceph task had switched ceph-osd to {binary}{at(switched[0])})'
    during = ' during dynamic initialisation (_dl_init), before main' if 'init' in lines else ''
    counted = ' (valgrind counted no allocation at all)' if unseen else ''
    fail = failure(ctx)
    cited = [h for h in (switched[0] if switched else None, lines['signal'],
                         lines.get('crimson'), lines['allocator'], lines.get('init'),
                         unseen[0] if unseen else None, crashed[0], fail) if h]
    return done(
        'crimson-osd-under-valgrind',
        f'osd.{osd} is a crimson OSD{how}, which the ceph task ran under valgrind memcheck, '
        f'and it died as it started: valgrind\'s report of it has a fatal {signame} raised '
        f'inside crimson\'s own {allocator} (in ceph-osd-crimson){during}, and the OSD\'s own '
        f'log has only "daemon-helper: command crashed with signal {number}". crimson\'s '
        f'allocator is built into its binary, where valgrind does not replace it{counted}, '
        'and it fails under valgrind, so no crimson OSD can run under it; the ceph task then '
        f'failed on osd.{osd}\'s exit while it waited for the OSDs to come up',
        *cited,
        key=f'crimson OSD under valgrind: fatal {signame} in its own {allocator} at start',
        osd_type='crimson', daemon=f'osd.{osd}', daemon_type='osd', signal=signame,
        validater='valgrind', log=fatal[0].file,
    )


def crimson_no_objectstore_fuse(ctx):
    """done if the failed command names a path under an OSD's objectstore FUSE mount
    (<osd data>/fuse), its host's stderr says that path has no such file or directory
    before the failure, a line before that turned the FUSE mount on, and the OSDs are
    crimson (tracker 84452, item FUSE scrub_test); None otherwise. Only the classic OSD has
    FuseStore, which mounts the store there; crimson accepts osd_objectstore_fuse and mounts
    nothing, so the path never exists."""
    found = FUSE_PATH.search(ctx.job.reason)
    host = ctx.facts.get('host', '')
    fail = failure(ctx)
    if not found or not host or not fail:
        return None
    path, osd = found.groups()
    missing = [h for h in ctx.search('teuthology.log',
                                     rf'\.{re.escape(host)}\.stderr:.*{re.escape(path)}.*'
                                     r'No such file or directory',
                                     'No such file or directory', max_hits=5)
               if h.line <= fail.line]
    if not missing:
        return None
    switched = ctx.search('teuthology.log', CRIMSON_BINARY,
                          'select_osd_binary: switching ceph-osd to', max_hits=1)
    pools = [] if switched else ctx.search('teuthology.log', CRIMSON_POOLS,
                                           'osd pool default crimson = True', max_hits=1)
    crimson = (switched or pools)[:1]
    if not crimson:
        return None
    asked = [h for h in ctx.search('teuthology.log', FUSE_ON, 'objectstore', max_hits=40)
             if h.line < missing[-1].line]
    if not asked:
        return None
    mine = [h for h in asked if re.search(rf'\bosd\.{osd}\b', h.text)]
    turned_on = (mine or asked)[0]
    task = ctx.facts.get('task', '')
    who = f'the {task} task' if task else 'the test'
    if switched:
        binary = re.search(CRIMSON_BINARY, switched[0].text).group(1)
        how = f' (the ceph task had switched ceph-osd to {binary}{at(switched[0])})'
    else:
        how = f' (the ceph task made every new pool a crimson pool{at(pools[0])})'
    return done(
        'crimson-no-objectstore-fuse',
        f'{who} turned on the OSDs\' objectstore FUSE mount{at(turned_on)} '
        '(osd_objectstore_fuse), to reach their objects as files under <osd data>/fuse, but '
        f'the OSDs are crimson{how}. Only the classic OSD mounts its store there (FuseStore); '
        f'crimson has none and mounts nothing, so {path} does not exist on {host}: '
        f'"No such file or directory"{at(missing[-1])}',
        crimson[0], turned_on, missing[-1], fail,
        key='crimson OSD has no objectstore FUSE mount: <osd data>/fuse path missing',
        osd_type='crimson', daemon=f'osd.{osd}', daemon_type='osd',
        feature='objectstore-fuse',
    )


@node('command/unexplained', 'Why did the command fail?')
def command_unexplained(ctx):
    command = ctx.facts.get('command', '')
    if (command.startswith('egrep ') or command.startswith('fgrep ') or command.startswith('grep ')) and ctx.facts.get('status') == '1':
        fail = failure(ctx)
        return done('not-found', f'"{command}" found nothing', fail,
                    key=f'{command}: not found')
    if 'valgrind' in ctx.job.reason and 'ceph-osd' in ctx.job.reason:
        found = crimson_osd_under_valgrind(ctx)
        if found:
            return found
    if '/var/lib/ceph/osd/' in ctx.job.reason and '/fuse' in ctx.job.reason:
        found = crimson_no_objectstore_fuse(ctx)
        if found:
            return found
    if command.startswith('rm -rf clone.client') and 'git clone' in command:
        failed_checkout = ctx.search(
            'teuthology.log',
            r"failed to check out '(\w+)' from https://\S+/ceph-ci\.git; will also try in https://\S+/ceph\.git",
            'failed to check out', 'ceph-ci.git',
        )
        unresolved = ctx.search(
            'teuthology.log',
            r'fatal: unable to access \S+: Could not resolve host: (\S+)',
            'Could not resolve host',
        )
        unable_tree = ctx.search(
            'teuthology.log',
            r'fatal: unable to read tree \((\w+)\)',
            'fatal: unable to read tree',
        )
        if failed_checkout and unresolved and unable_tree:
            dns_host = re.search(r'Could not resolve host: (\S+)', unresolved[0].text).group(1)
            ref = re.search(r"failed to check out '(\w+)'", failed_checkout[0].text).group(1)
            return done(
                'git-clone-ci-dns-fallback-missing-tree',
                f'workunit git clone of ceph-ci ref {ref} failed{at(unresolved[0])} due to DNS failure '
                f'("Could not resolve host: {dns_host}"); the fallback clone from ceph.git then failed '
                f'at checkout because ref {ref} was only on ceph-ci',
                unresolved[0], failed_checkout[0], unable_tree[0],
                key=f'git clone ceph-ci: Could not resolve host: {dns_host}, fallback ceph.git missing tree',
                dns_host=dns_host, ref=ref,
            )
        if failed_checkout and not unable_tree:
            ci_dns = ctx.search(
                'teuthology.log',
                r"fatal: unable to access 'https://github\.com/ceph/ceph-ci\.git/': Could not resolve host: (\S+)",
                'Could not resolve host', 'ceph-ci.git/',
            )
            ceph_dns = ctx.search(
                'teuthology.log',
                r"fatal: unable to access 'https://github\.com/ceph/ceph\.git/': Could not resolve host: (\S+)",
                'Could not resolve host', 'ceph/ceph.git/',
            )
            if ci_dns and ceph_dns:
                dns_host = re.search(r'Could not resolve host: (\S+)', ceph_dns[0].text).group(1)
                ref = re.search(r"failed to check out '(\w+)'", failed_checkout[0].text).group(1)
                return done(
                    'git-clone-dns-both-failed',
                    f'workunit git clone of ref {ref} failed{at(ci_dns[0])} from ceph-ci.git and again{at(ceph_dns[0])} '
                    f'from ceph.git, both because DNS could not resolve {dns_host} '
                    f'("Could not resolve host: {dns_host}")',
                    ci_dns[0], failed_checkout[0], ceph_dns[0],
                    key=f'git clone ceph-ci and ceph: Could not resolve host: {dns_host}',
                    dns_host=dns_host, ref=ref,
                )
    if command == 'test -s cephadm && test $(stat -c%s cephadm)':
        download = ctx.search('teuthology.log',
                              r'Downloading cephadm \(repo \S+ ref (\S+)\)\.\.\.',
                              'Downloading cephadm')
        size_check = ctx.search('teuthology.log',
                                r'\.stdout:[-rwx.]+\s+\d+\s+\S+\s+\S+\s+(\d+)\s+.*cephadm',
                                '.stdout:')
        if download and size_check:
            ref = re.search(r'Downloading cephadm \(repo \S+ ref (\S+)\)\.\.\.', download[0].text).group(1)
            size = re.search(r'\.stdout:[-rwx.]+\s+\d+\s+\S+\s+\S+\s+(\d+)\s+', size_check[0].text).group(1)
            return done('download-cephadm-failed',
                        f'downloading cephadm ref {ref} from github failed: '
                        f'the downloaded file was only {size} bytes long (expected > 1000 bytes)',
                        download[0], size_check[0],
                        key='download cephadm: file too small')
    if command.startswith('cbt-venv/bin/python cbt/cbt.py'):
        pid_err = ctx.search('teuthology.log', r"KeyError: 'pid'", "KeyError: 'pid'")
        if pid_err:
            return done('cbt-perf-keyerror-pid',
                        f'cbt perf_monitoring.py raised KeyError: pid{at(pid_err[0])}: '
                        "the perf args template contains {pid} but only perf_dir is "
                        'passed to format(), raising KeyError when building the perf command',
                        pid_err[0],
                        key='cbt perf_monitoring.py: KeyError: pid')
    if command.startswith('rados ') and ' bench' in command:
        timed_out = ctx.search('teuthology.log',
                               r'stderr:error during benchmark: \(110\) Connection timed out',
                               'error during benchmark')
        recovery = ctx.search('teuthology.log',
                              r'^AssertionError: wait_for_recovery: failed before timeout expired',
                              'wait_for_recovery: failed before timeout expired')
        peered = ctx.search('teuthology.log', r"'state': 'undersized\+peered'",
                            'undersized+peered')
        if timed_out and recovery and peered:
            return done('radosbench-undersized-peered',
                        f'rados bench timed out (110){at(timed_out[0])} because PGs of its pool '
                        'were stuck undersized+peered and never went active; the thrasher '
                        'then failed wait_for_recovery on the same PGs',
                        timed_out[0], peered[0], recovery[0],
                        key='rados bench: timed out, PGs undersized+peered, wait_for_recovery failed')
    if command.startswith('cephadm ') and ' shell' in command:
        inactive = ctx.search('teuthology.log', r'CephMgrPrometheusModuleInactive', 'CephMgrPrometheusModuleInactive')
        if inactive:
            return done('prometheus-module-inactive',
                        f'the command failed because the "CephMonDown" alert was not firing, '
                        f'but instead "CephMgrPrometheusModuleInactive" was firing{at(inactive[0])}: '
                        f'the mgr/prometheus module was deadlocked or inactive',
                        inactive[0],
                        key='prometheus module inactive: CephMgrPrometheusModuleInactive is firing')
        compared = ctx.search('teuthology.log',
                              r"stderr:\+ jq .*--arg crushloc '\{[^']*\}'.*\.crush_location == \$crushloc",
                              'crush_location == $crushloc')
        listed = ctx.search('teuthology.log',
                            r'"crush_location":\[\{"key":"[^"]*","val":"',
                            '"crush_location":[{"key"')
        if compared and listed:
            return done('crush-location-json-mismatch',
                        f'a jq check compared a mon crush_location with a string{at(compared[0])}, '
                        'but ceph mon dump --format json gives crush_location as a list of '
                        'key/val objects, so the comparison is false although the location was set',
                        compared[0], listed[0],
                        key='mon dump json: crush_location list compared to a string')
        not_empty = ctx.search('teuthology.log',
                               r'stdout:Failed to remove host (\S+) from the CRUSH map: '
                               r'osd crush remove failed: \(39\) Directory not empty',
                               'Failed to remove host', 'Directory not empty')
        still_there = ctx.search('teuthology.log',
                                 r'stdout:Saw (\S+) in CRUSH map after it should have been removed',
                                 'Saw ', 'in CRUSH map after it should have been removed')
        if not_empty and still_there:
            crush_host = re.search(r'Failed to remove host (\S+) from', not_empty[0].text).group(1)
            purge = ctx.search('teuthology.log',
                               r'cmd: osd purge-actual failed with: (osd\.\d+) is not `down`',
                               'osd purge-actual failed', 'is not `down`')
            lines = [not_empty[0], still_there[0]] + purge[:1]
            return done('host-rm-crush-bucket-not-empty',
                        f'"ceph orch host rm {crush_host} --rm-crush-entry" could not remove the host '
                        f'from the CRUSH map{at(not_empty[0])}: its CRUSH bucket was not empty (ENOTEMPTY, -39), '
                        'because the host drain had ended while the last OSD was still being purged; '
                        f'the test then found {crush_host} in the CRUSH map{at(still_there[0])} and exited 1',
                        *lines,
                        key='ceph orch host rm --rm-crush-entry: osd crush remove failed, Directory not empty',
                        crush_host=crush_host)
        if (re.search(r'--image quay\.io/ceph/ceph:v\d+\.\d+\.\d+ ', command + ' ')
                and 'ceph versions | jq' in ctx.job.reason
                and 'overall | length == 1' in ctx.job.reason):
            unloaded = ctx.search('teuthology.log',
                                  r"Module '([a-z_]+)' is not enabled/loaded \(required by command "
                                  r"'orch upgrade status'\)",
                                  'is not enabled/loaded', 'orch upgrade status')
            running = ctx.search('teuthology.log',
                                 r'stdout:\s+"message": "Currently upgrading \w+ daemons"',
                                 'Currently upgrading')
            paused = ctx.search('teuthology.log', r'Upgrade: Paused due to (UPGRADE_[A-Z_]+)',
                                'Upgrade: Paused due to')
            malformed = ctx.search('teuthology.log',
                                   r'auth: error parsing file \S+/keyring: error setting modifier '
                                   r'for \[[^\]]+\] type=key val=Ag\S*: Malformed input',
                                   'Malformed input')
            if unloaded and running and not paused and not malformed:
                module = re.search(r"Module '([a-z_]+)'", unloaded[0].text).group(1)
                return done('mgr-modules-not-loaded-upgrade-status',
                            f'the version check "ceph versions | jq .overall | length == 1" was false '
                            'because the upgrade was still running: the wait loop\'s '
                            f'"ceph orch upgrade status" failed{at(unloaded[0])} because the mgr '
                            f'that had just restarted had not loaded its {module} module yet '
                            '("is not enabled/loaded"), so the loop took the upgrade to be over '
                            'and the check ran while mons and osds were still on the old release: '
                            'the mgr advertises itself as active before its modules have loaded',
                            unloaded[0], running[0],
                            key='ceph versions check: upgrade status failed, mgr module not loaded just after a mgr restart',
                            module=module)
        if ctx.facts.get('status') == '7':
            curled = ctx.search('teuthology.log',
                                r'stderr:\+ curl .*:(?:9100|3000|9095|9093)\b',
                                'stderr:+ curl')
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
            if curled and placed and health:
                daemon = re.search(r'Failed while placing (\S+) on', placed[0].text).group(1)
                return done(
                    'registry-pull-failed',
                    f'a curl to a monitoring daemon could not connect (status 7){at(curled[0])} because '
                    f'the daemons never ran: cephadm could not place {daemon}{at(placed[0])} as the '
                    'container registry refused its image pull (a 5xx or TLS timeout from quay.io)',
                    curled[0],
                    placed[0],
                    health[0],
                    key='cephadm: daemon placement failed, container registry error',
                    error='registry-pull-failed',
                )
    return unknown('none of the failures this node knows')
# learned: 2026-10-30 bob-analyst, from skanta-2026-04-21_10:56:08-rados-wip-bharath2-testing-2026-04-21-1241-distro-default-trial/165899, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-23 Bob, from skanta-2026-11-04_05:01:14-rados-wip-bharath30-testing-20261103.033156-main-distro-default-trial/709752, as qa_triage (bob+files) said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845314, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844700, as Claude Code for aainscow, as the reviewer said
