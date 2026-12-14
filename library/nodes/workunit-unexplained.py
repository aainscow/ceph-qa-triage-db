import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, command_name, failure, short

EXAMPLES = {
    'skanta-2026-11-22_04:14:32-rados-wip-bharath33-testing-20261121.050659-main-distro-default-trial/780915': 'workunit/unexplained/cephadm-module-resource-tracker-broken-pipe',
    'skanta-2026-11-22_04:14:32-rados-wip-bharath33-testing-20261121.050659-main-distro-default-trial/780911': 'workunit/unexplained/sys-getrefcount-assertion',
    'skanta-2026-10-17_23:46:38-rados-wip-bharath17-testing-20261016.230103-main-distro-default-trial/650944': 'workunit/unexplained/iscsi-gwcli-host-not-found',
    'yuriw-2026-10-21_19:23:54-rados-wip-yuri14-testing-20261021.151926-tentacle-distro-default-trial/664818': 'workunit/unexplained/ceph-pg-query-hung/osd-killed-pg-query-no-timeout',
    'nmordech-2026-02-25_11:36:23-rados-wip-rocky10-branch-of-the-day-2026-02-24-1771941190-distro-default-trial/70083': 'workunit/unexplained/ceph-pg-query-hung/osd-killed-pg-query-no-timeout',
    'yuriw-2026-10-21_19:23:54-rados-wip-yuri14-testing-20261021.151926-tentacle-distro-default-trial/664947': 'workunit/unexplained/backfill-prio-not-in-progress',
    'yuriw-2026-10-21_19:23:54-rados-wip-yuri14-testing-20261021.151926-tentacle-distro-default-trial/664703': 'workunit/unexplained/grafana-invalid-ip-address',
    'skanta-2026-10-03_22:27:10-rados-wip-bharath5-testing-20261003.131043-main-distro-default-trial/605162': 'workunit/unexplained/cephtool-hang',
    'lflores-2026-07-17_23:28:16-rados-wip-lflores-testing-3-2026-07-17-1417-distro-default-trial/374619': 'workunit/unexplained/cephtool-osd-epoch-race',
    'pdonnell-2026-10-18_19:34:31-rados-wip-pdonnell-testing-20261018.171440-main-distro-default-trial/654262': 'workunit/unexplained/cephtool-wait-for-clean-pgs-peering',
    'skanta-2026-06-24_04:55:40-rados-wip-bharath14-testing-2026-06-19-0657-tentacle-distro-default-trial/311608': 'workunit/unexplained/cephtool-mds-not-configured',
    'yuriw-2026-02-24_16:22:43-rados-wip-yuri6-testing-2026-02-22-1629-squid-distro-default-trial/68630': 'workunit/unexplained/cephtool-tmp-foo-rm-not-permitted',
    'skanta-2026-01-28_09:27:17-rados-wip-bharath2-testing-2026-01-27-0639-squid-distro-default-trial/23144': 'workunit/unexplained/cephtool-tmp-foo-rm-not-permitted',
    'yuriw-2026-02-24_16:22:43-rados-wip-yuri6-testing-2026-02-22-1629-squid-distro-default-trial/68636': 'workunit/unexplained/cephtool-tmp-foo-rm-not-permitted',
    'yuriw-2026-02-24_16:22:43-rados-wip-yuri6-testing-2026-02-22-1629-squid-distro-default-trial/68640': 'workunit/unexplained/cephtool-tmp-foo-rm-not-permitted',
    'skanta-2026-07-12_15:01:05-rados-wip-bharath4-testing-2026-07-09-1342-distro-default-trial/358456': 'workunit/unexplained/test-repos-gpg-404',
    'skanta-2026-07-02_01:10:52-rados-wip-bharath2-testing-2026-07-01-2021-tentacle-distro-default-trial/335065': 'workunit/unexplained/test-repos-release-file-missing',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844828': 'workunit/unexplained/test-repos-shaman-repo-not-found',
    'skanta-2026-03-25_22:46:45-rados-wip-bharath8-testing-2026-03-25-1848-distro-default-trial/122165': 'workunit/unexplained/ceph-post-file-drop-unreachable',
    'jayaprakash-2026-02-06_12:54:34-rados-jaya-bs-testing-05-02-2026-distro-default-trial/38187': 'workunit/unexplained/dencoder-decode-failure',
    'jayaprakash-2026-03-20_14:58:50-rados-aclamk-fcm-2026-03-20-1106-distro-default-trial/113276': 'workunit/unexplained/dencoder-decode-failure',
    'skanta-2026-06-17_03:50:08-rados-wip-yuri7-testing-2026-06-16-0346-distro-default-trial/296715': 'workunit/unexplained/test-localpool-unrecognized-config-option',
    'skanta-2026-04-13_14:09:46-rados-wip-bharath11-testing-2026-04-13-1517-distro-default-trial/148464': 'workunit/unexplained/test-librados-build-git-ceph-com-html',
    'jayaprakash-2026-07-24_10:10:00-rados-wip-jaya-bs-testing-umbrella-23-07-2026-distro-default-trial/396304': 'workunit/unexplained/ganesha-nfsv3-tcp-register',
    'skanta-2026-05-27_06:21:57-rados-wip-bharath4-testing-2026-05-27-1003-distro-default-trial/240019': 'workunit/unexplained/ganesha-nfsv3-tcp-register',
    'yuriw-2026-05-15_14:18:16-rados-wip-yuri-testing-2026-05-14-1648-distro-default-trial/213609': 'workunit/unexplained/ganesha-nfsv3-udp-register',
    'skanta-2026-04-09_03:57:47-rados-wip-bharath16-testing-2026-04-08-1405-distro-default-trial/141123': 'workunit/unexplained/ganesha-io-flusher-eperm',
    'skanta-2026-10-28_03:11:19-rados-wip-bharath14-testing-20261027.071324-main-distro-default-trial/684984': 'workunit/unexplained/osdmap-pruned-epoch-wrong-bytes',
    'skanta-2026-10-28_03:26:26-rados-wip-bharath28-testing-20261027.075645-squid-distro-default-trial/685166': 'workunit/unexplained/osdmap-pruned-epoch-wrong-bytes',
    'lflores-2026-11-10_03:03:20-rados-wip-lflores-testing-3-2026-11-09-2115-distro-default-gibba/738431': 'workunit/unexplained/bootstrap-mon-restart-failed',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844675': 'workunit/unexplained/crimson-pool-tiering-not-supported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844903': 'workunit/unexplained/crimson-pool-tiering-not-supported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845316': 'workunit/unexplained/crimson-pool-created-autoscale-off',
}


# Crimson OSDs do not support cache tiering: the monitor refuses "ceph osd tier add"
# (and the other tier commands) on a crimson cluster's pools with EINVAL. A workunit
# that runs its tiering tests there anyway, such as cephtool/test.sh's test_tiering_*
# under the osd_type/crimson facet, then exits 22 (EINVAL) under set -e.
CRIMSON_TIERING = re.compile(r"Error EINVAL: pool '([^']+)' is a crimson pool, "
                             r"tiering features are not supported")
# A command a workunit traced: cephtool/test.sh's own PS4 (script:line: function:  command),
# or set -x's (+ command).
TRACED = re.compile(r'tasks\.workunit\.[\w.-]+\.stderr:'
                    r'(?:\S*/qa/workunits/\S+?:\d+: (\w*):\s+|\++ )(.+?)\s*$')


# A crimson pool's pg autoscaling is always off. Crimson cannot change a pool's pg_num or
# pgp_num (it neither splits nor merges PGs), so the monitor creates every crimson pool
# with pg_autoscale_mode off, whatever osd_pool_default_pg_autoscale_mode says, and with
# no error where the create asks for no mode (one that asks for another mode is refused:
# workunit/set-e/crimson-pool-autoscale-mode-not-off). Under osd_type/crimson the mon has
# 'osd pool default crimson = True', so every pool a workunit creates is one. A workunit
# that creates a pool where new pools should get pg autoscaling on, and then checks that
# its mode is on, fails that check: mon/test_noautoscale_flag.sh unsets noautoscale,
# creates pool_b, prints 'pool_b autoscale_mode: off' and fails 'test 0 -eq 1' on its
# count of the pools whose AUTOSCALE is on. The mon's own log shows the pool queued for
# creation with 'autoscale_mode off' and the pool flag crimson.
CRIMSON_OSD = r'select_osd_binary: switching ceph-osd to \S*ceph-osd-crimson'
CRIMSON_POOLS = (r'\[mon\] osd pool default crimson = [Tt]rue\b|'
                 r'\bosd_pool_default_crimson\W+[Tt]rue\b')
# The ceph task's setting that new pools get pg autoscaling on, for the mon or for all:
# without it teuthology's own [global] setting makes every new pool off, crimson or not.
AUTOSCALE_ON = re.compile(r'INFO:tasks\.ceph:\[(mon|global)\] (osd[ _]pool[ _]default[ _]pg[ _]'
                          r'autoscale[ _]mode = (?:[Tt]rue|on))\s*$')
# A pool's autoscale mode read as off, as the workunit printed it: its own echo
# ('pool_b autoscale_mode: off'), or what 'ceph osd pool get <pool> pg_autoscale_mode' says.
MODE_OFF = re.compile(r'tasks\.workunit\.[\w.-]+\.stdout:(?:(\S+) )?(?:pg_)?autoscale_mode: '
                      r'off\s*$')
MODE_GET = re.compile(r'\bosd pool get (\S+) pg_autoscale_mode\b')
# The noautoscale flag's state, as 'ceph osd pool set|unset|get noautoscale' answers.
NOAUTOSCALE = re.compile(r'tasks\.workunit\.[\w.-]+\.std(?:out|err):noautoscale is '
                         r'(set|unset|on|off)\b')
# An 'osd pool create' that asks for an autoscale mode itself.
ASKED_MODE = re.compile(r'--(?:pg[_-])?autoscale[_-]mode\b')
# A command the workunit traced with set -x (+ command), and a shell comparison.
XTRACED = re.compile(r'tasks\.workunit\.[\w.-]+\.stderr:\++ (.+?)\s*$')
COMPARED = re.compile(r'^(?:test|\[\[?)\s')
MON_LOGS = 'remote/*/log/ceph-mon.*.log*'


def crimson_pool_autoscale_off(ctx, fail):
    """done if the workunit failed a check just after it read, as off, the autoscale mode
    of a pool it had created without asking for a mode, where new pools should get pg
    autoscaling on, in a job whose OSDs or pools are crimson; None otherwise."""
    if not fail:
        return None
    said = [h for h in ctx.between(max(1, fail.line - 400), fail.line)
            if 'tasks.workunit.' in h.text]
    reports = [h for h in said if MODE_OFF.search(h.text)]
    traced = [h for h in said if XTRACED.search(h.text)]
    if not reports or not traced:
        return None
    check = traced[-1]
    checked = XTRACED.search(check.text).group(1)
    if not COMPARED.search(checked):
        return None
    for report in reversed(reports):
        if report.line > check.line:
            continue
        pool = MODE_OFF.search(report.text).group(1)
        if not pool:
            got = [MODE_GET.search(XTRACED.search(h.text).group(1))
                   for h in traced if h.line < report.line]
            got = [m for m in got if m]
            pool = got[-1].group(1) if got else ''
        if not pool:
            continue
        creates = re.compile(r'\bosd pool create ' + re.escape(pool) + r'(?:\s|$)')
        made = [h for h in traced if h.line < report.line and
                creates.search(XTRACED.search(h.text).group(1))]
        if not made:
            continue
        create = made[-1]
        command = XTRACED.search(create.text).group(1)
        if ASKED_MODE.search(command):
            continue
        answer = re.compile(r"\.stderr:pool '" + re.escape(pool) + r"' created\s*$")
        created = [h for h in said if create.line < h.line < report.line and
                   answer.search(h.text)]
        errors = [h for h in said if h.line > create.line and
                  re.search(r'\bError E[A-Z]+\b', h.text)]
        if not created or errors:
            continue
        # The noautoscale flag makes every new pool off: it must not be set at the create.
        states = [h for h in ctx.search('teuthology.log', NOAUTOSCALE.pattern, 'noautoscale is',
                                        max_hits=20) if h.line < create.line]
        if states and NOAUTOSCALE.search(states[-1].text).group(1) in ('set', 'on'):
            continue
        default_on = [h for h in ctx.search('teuthology.log', AUTOSCALE_ON.pattern,
                                            'autoscale mode = ', 'autoscale_mode = ',
                                            max_hits=1) if h.line < create.line]
        osds = [h for h in ctx.search('teuthology.log', CRIMSON_OSD, 'select_osd_binary',
                                      max_hits=1) if h.line < create.line]
        pools = [h for h in ctx.search('teuthology.log', CRIMSON_POOLS,
                                       '[mon] osd pool default crimson',
                                       'osd_pool_default_crimson', max_hits=1)
                 if h.line < create.line]
        if not default_on or not (osds or pools):
            return None
        # The mon's own log: the pool queued for creation, as a crimson pool with
        # autoscale_mode off, at the epoch of its create's ack.
        mon = []
        acked = ctx.search(MON_LOGS, r"pool '" + re.escape(pool) + r"' created v(\d+)",
                           f"pool '{pool}' created", max_hits=1)
        if acked:
            epoch = re.search(r"' created v(\d+)", acked[0].text).group(1)
            mon = ctx.search(MON_LOGS, r'queueing pool create for \d+ .*\bautoscale_mode off '
                             r'last_change ' + epoch + r' flags \S*\bcrimson\b',
                             'queueing pool create for', max_hits=1)
        conf = AUTOSCALE_ON.search(default_on[0].text)
        script = ctx.facts.get('workunit', '')
        shown = []
        if osds:
            shown.append(f'ceph-osd was switched to ceph-osd-crimson{at(osds[0])}')
        if pools:
            shown.append('the mon has osd pool default crimson = true')
        crimson = ' and '.join(shown)
        flag = ''
        if states:
            said_flag = re.search(r'noautoscale is \w+', states[-1].text).group(0)
            flag = f', with the noautoscale flag unset ("{said_flag}"{at(states[-1])})'
        queued = ''
        if mon:
            queued = (f'; the monitor had queued it for creation as a crimson pool with '
                      f'autoscale_mode off{at(mon[0])}')
        return done('crimson-pool-created-autoscale-off',
                    f"{script} created pool '{pool}' with \"{short(command, 80)}\""
                    f'{at(create)}{flag}, in a job whose ceph task set '
                    f'"[{conf.group(1)}] {conf.group(2)}" so that new pools get pg autoscaling '
                    f"on; but the workunit read the pool's autoscale mode as off{at(report)}"
                    f'{queued}, so its check "{short(checked, 60)}" failed{at(check)}. The job '
                    f'runs crimson OSDs ({crimson}), so every pool it creates is a crimson pool, '
                    "and crimson cannot change a pool's pg_num or pgp_num: the monitor creates "
                    'crimson pools with pg autoscaling off whatever the default says, without an '
                    f'error. {script} tests pg autoscaling, which only classic OSDs have',
                    check, report, create, *created, *mon, *states[-1:], default_on[0],
                    *osds, *pools,
                    key=f'{script}: crimson pool created with pg_autoscale_mode off, '
                        'check expected on',
                    script=ctx.facts.get('script', ''), pool=pool, osd_type='crimson')
    return None


@node('workunit/unexplained', 'Why did the workunit fail?')
def workunit_unexplained(ctx):
    if ctx.facts.get('workunit', '') == 'rados/test_python.sh':
        refcount = ctx.search('teuthology.log',
                              r'>\s+eq\(sys\.getrefcount\(\w+\), 2\)',
                              'sys.getrefcount')
        python = ctx.search('teuthology.log',
                            r'platform linux -- Python 3\.(?:1[4-9]|[2-9]\d)\.\d+',
                            'platform linux -- Python')
        if refcount and python:
            version = re.search(r'Python (\d+\.\d+\.\d+)', python[0].text).group(1)
            return done('sys-getrefcount-assertion',
                        f'test_rados.py asserted sys.getrefcount() of an aio completion == 2'
                        f'{at(refcount[0])} but got 1 under Python {version}: the exact '
                        'reference count the test hard-codes does not hold on this Python, '
                        'so the test fails although the reads completed correctly',
                        refcount[0], python[0],
                        key='test_rados.py: sys.getrefcount(comp) == 2 fails under Python 3.14',
                        script=ctx.facts.get('script', ''))
    if ctx.facts.get('workunit', '') == 'mgr/test_mgr_module_loading_time.sh':
        constructed = ctx.search('teuthology.log',
                                 r"mgr load Failed to construct class in 'cephadm'",
                                 "Failed to construct class in 'cephadm'")
        broken_pipe = ctx.search('teuthology.log',
                                 r'BrokenPipeError: \[Errno 32\] Broken pipe',
                                 'BrokenPipeError')
        tracker = ctx.search('teuthology.log',
                             r'multiprocessing/resource_tracker\.py", line \d+, in _write',
                             'resource_tracker.py')
        if constructed and broken_pipe and tracker:
            return done('cephadm-module-resource-tracker-broken-pipe',
                        f'the cephadm mgr module could not be constructed{at(constructed[0])}: '
                        'creating its multiprocessing ThreadPool failed with BrokenPipeError in '
                        "multiprocessing's resource tracker (Python 3.14, Ubuntu 26.04), so the "
                        'module never loaded and the workunit found no orchestrator backend',
                        constructed[0], tracker[0], broken_pipe[0],
                        key='test_mgr_module_loading_time.sh: cephadm mgr module fails to load '
                            '(BrokenPipeError in multiprocessing resource_tracker)',
                        script=ctx.facts.get('script', ''))
    if ctx.facts.get('workunit', '').startswith('post-file.sh'):
        unreachable = ctx.search('teuthology.log',
                                 r'ssh: connect to host drop\.ceph\.com port \d+: .+',
                                 'ssh: connect to host drop.ceph.com')
        if unreachable:
            return done('ceph-post-file-drop-unreachable',
                        f'ceph-post-file could not upload to drop.ceph.com{at(unreachable[0])}: '
                        'the ssh connection failed because the host is unreachable, so ssh '
                        'exited with status 255 and the workunit failed',
                        unreachable[0],
                        key='post-file.sh: ssh to drop.ceph.com failed',
                        script=ctx.facts.get('script', ''))
    if ctx.facts.get('workunit', '').startswith('cephadm/test_cephadm.sh'):
        err = ctx.search('teuthology.log', r'grafana-apiserver.*invalid IP address: [^\s\]]+',
                         'invalid IP address')
        gone = ctx.search('teuthology.log', r'grafana is not available', 'grafana is not available')
        if err and gone:
            address = re.search(r'invalid IP address: ([^\s\]]+)', err[0].text).group(1)
            return done('grafana-invalid-ip-address',
                        f'grafana.a exited at startup{at(err[0])} because its grafana-apiserver '
                        f'rejected the address "{address}" as an invalid IP address, so the '
                        'workunit never reached grafana on port 3000',
                        err[0], gone[0],
                        key='test_cephadm.sh: grafana invalid IP address', address=address)
        nfs_gone = ctx.search('teuthology.log', r'nfs is not available', 'nfs is not available')
        nfs_v3_udp = ctx.search(
            'teuthology.log',
            r'ganesha\.nfsd.*__Register_program :DISP :MAJ :Cannot register NFS V3 on UDP',
            'Cannot register NFS V3 on UDP',
        )
        if nfs_v3_udp and nfs_gone:
            return done(
                'ganesha-nfsv3-udp-register',
                f'test_cephadm.sh deployed nfs.a but ganesha.nfsd could not register '
                f'NFS V3 on UDP{at(nfs_v3_udp[0])}: no portmapper (rpcbind) was running '
                'and Enable_UDP = false was missing from samples/nfs.json, so Ganesha '
                'exited with status 2 (INVALIDARGUMENT) and the NFS service never '
                'became available',
                nfs_v3_udp[0], nfs_gone[0],
                key='test_cephadm.sh: ganesha Cannot register NFS V3 on UDP',
                script=ctx.facts.get('script', ''),
            )
        nfs_v3_tcp = ctx.search(
            'teuthology.log',
            r'ganesha\.nfsd.*__Register_program :DISP :MAJ :Cannot register NFS V3 on TCP',
            'Cannot register NFS V3 on TCP',
        )
        if nfs_v3_tcp and nfs_gone:
            return done(
                'ganesha-nfsv3-tcp-register',
                f'test_cephadm.sh deployed nfs.a but ganesha.nfsd could not register '
                f'NFS V3 on TCP{at(nfs_v3_tcp[0])}: no rpcbind/portmapper was running on Rocky 10, '
                'so Ganesha exited with status 2 (INVALIDARGUMENT) and the NFS service '
                'never became available',
                nfs_v3_tcp[0], nfs_gone[0],
                key='test_cephadm.sh: ganesha Cannot register NFS V3 on TCP',
                script=ctx.facts.get('script', ''),
            )
        io_flusher = ctx.search(
            'teuthology.log',
            r'ganesha\.nfsd.*FATAL :Failed to PR_SET_IO_FLUSHER with EPERM',
            'Failed to PR_SET_IO_FLUSHER with EPERM',
        )
        if io_flusher and nfs_gone:
            return done(
                'ganesha-io-flusher-eperm',
                f'test_cephadm.sh deployed nfs.a but ganesha.nfsd exited immediately'
                f'{at(io_flusher[0])}: on Rocky 10 the container lacks CAP_SYS_ADMIN so '
                'prctl(PR_SET_IO_FLUSHER) returns EPERM, and ganesha treats it as fatal '
                'because allow_set_io_flusher_fail was not set in samples/nfs.json, '
                'so the NFS service never became available',
                io_flusher[0], nfs_gone[0],
                key='test_cephadm.sh: ganesha Failed to PR_SET_IO_FLUSHER with EPERM',
                script=ctx.facts.get('script', ''),
            )
        restarting = ctx.search('teuthology.log', r'Restarting the monitor\.\.\.',
                                'Restarting the monitor')
        restart_failed = ctx.search(
            'teuthology.log',
            r'Non-zero exit code \d+ from systemctl restart ceph-\S+@mon\.\S+',
            'from systemctl restart')
        if restarting and restart_failed and restarting[0].line < restart_failed[0].line:
            return done(
                'bootstrap-mon-restart-failed',
                f'cephadm bootstrap in test_cephadm.sh failed at its last step{at(restart_failed[0])}: '
                '"systemctl restart" of the new mon.a unit returned an error, so cephadm rolled '
                'the cluster back and the workunit exited with status 1',
                restarting[0], restart_failed[0],
                key='test_cephadm.sh: cephadm bootstrap systemctl restart of mon.a failed',
                script=ctx.facts.get('script', ''),
            )
    if ctx.facts.get('workunit', '').startswith('cephadm/test_repos.sh'):
        gpg_404 = ctx.search(
            'teuthology.log',
            r'Status code: 404 for https://download\.ceph\.com/keys/release\.gpg',
            'Status code: 404', 'release.gpg',
        )
        if gpg_404:
            return done(
                'test-repos-gpg-404',
                f'test_repos.sh failed{at(gpg_404[0])}: download.ceph.com/keys/release.gpg '
                'returned HTTP 404 (the file was missing from the server), so DNF aborted '
                'the cephadm package install',
                gpg_404[0],
                key='test_repos.sh: release.gpg 404 from download.ceph.com',
                script=ctx.facts.get('script', ''),
            )
        no_release = ctx.search(
            'teuthology.log',
            r"The repository 'https://download\.ceph\.com/debian-\S+ \S+ Release' does not have a Release file",
            'does not have a Release file', 'download.ceph.com',
        )
        if no_release:
            return done(
                'test-repos-release-file-missing',
                f'test_repos.sh failed{at(no_release[0])}: cephadm add-repo configured a '
                'download.ceph.com apt repository that was never published for this Ubuntu '
                'release, so apt-get update found no Release file (404)',
                no_release[0],
                key='test_repos.sh: download.ceph.com apt repo has no Release file',
                script=ctx.facts.get('script', ''),
            )
        # 'cephadm add-repo --dev <branch>' asks shaman for the branch's repository for
        # the host's distro; a 404 there (not a 5xx, which is a transient outage) means
        # shaman has no such repository, as for main on centos/10 (Rocky 10 hosts).
        shaman_404 = ctx.search(
            'teuthology.log',
            r'HTTP Error 404: Not Found, failed to fetch https://shaman\.ceph\.com/api/repos/\S+',
            'failed to fetch https://shaman.ceph.com/api/repos/',
        )
        not_in_shaman = ctx.search(
            'teuthology.log',
            r'repository not found in shaman',
            'repository not found in shaman',
        )
        if shaman_404 and not_in_shaman:
            repo = re.search(r'/api/repos/[^/\s]+/([^/\s]+)/[^/\s]+/([^/\s]+/[^/\s]+)/repo',
                             shaman_404[0].text)
            ref, distro = repo.groups() if repo else ('dev', 'this distro')
            asked = ctx.search('teuthology.log', r'add-repo --dev \S+', 'add-repo --dev')
            return done(
                'test-repos-shaman-repo-not-found',
                f'test_repos.sh ran "cephadm add-repo --dev {ref}", and shaman.ceph.com had no '
                f'{ref} repository for {distro}{at(shaman_404[0])}: it answered HTTP 404 '
                '("repository not found in shaman"), so cephadm raised an error and the '
                'script exited 1 under set -e',
                *asked[:1], not_in_shaman[0], shaman_404[0],
                key='test_repos.sh: cephadm add-repo --dev: shaman has no repo for the distro (404)',
                script=ctx.facts.get('script', ''), shaman_repo=f'{ref} {distro}',
            )
    if ctx.facts.get('workunit', '') == 'mon/test_mon_osdmap_prune.sh':
        fail = failure(ctx)
        if fail:
            wrong_bytes = ctx.search(
                'teuthology.log',
                r'mon_command_ack\(\[\{"prefix": "osd getmap", "epoch": \d+\}\]=0.*\) ==== \d+\+0\+3822',
                'osd getmap', '+0+3822',
            )
            if wrong_bytes:
                epoch_m = re.search(r'"epoch": (\d+)', wrong_bytes[0].text)
                epoch = epoch_m.group(1) if epoch_m else 'unknown'
                return done(
                    'osdmap-pruned-epoch-wrong-bytes',
                    f'test_mon_osdmap_prune.sh: monitor returned 3822 bytes (a monmap payload)'
                    f' for osd getmap epoch {epoch}{at(wrong_bytes[0])}: osdmaptool decoded '
                    f'epoch 0 / election_strategy instead of epoch {epoch}, so grep failed '
                    'and test_osdmap returned 1; under monthrash the newly-elected leader '
                    'had not yet written the pinned full map to its store',
                    wrong_bytes[0],
                    key='test_mon_osdmap_prune.sh: monitor returned monmap bytes for osd getmap',
                    workunit=ctx.facts.get('workunit', ''),
                )
            dup_failed = ctx.search(
                'teuthology.log',
                r'monclient: _finish_command 3 = system:0 got osdmap epoch \d+',
                'osd getmap', '_finish_command 3',
            )
            if dup_failed:
                epoch_m = re.search(r'got osdmap epoch (\d+)', dup_failed[0].text)
                epoch = epoch_m.group(1) if epoch_m else 'unknown'
                return done(
                    'osdmap-pruned-epoch-wrong-bytes',
                    f'test_mon_osdmap_prune.sh: monitor returned inconsistent data for '
                    f'osd getmap epoch {epoch}{at(dup_failed[0])}: the duplicate-command '
                    'check ran the same getmap twice but the second reply differed from the '
                    'first (the monitor reconstructed the pruned epoch non-deterministically '
                    'under thrash), so ceph osd getmap exited 1 and test_osdmap returned 1',
                    dup_failed[0],
                    key='test_mon_osdmap_prune.sh: osd getmap DUP check inconsistency for pruned epoch',
                    workunit=ctx.facts.get('workunit', ''),
                )
    fail = failure(ctx)
    # A ceph command the workunit ran was refused because the cluster's OSDs are crimson,
    # which support no cache tiering: the refusal must be the last ceph error the workunit
    # wrote before it failed, and the workunit must have exited with its EINVAL (22). Only
    # a crimson pool draws this refusal, so the answer gives osd_type=crimson, as the
    # tree's other branches for crimson jobs that need classic-only features do.
    if fail and 'status 22' in ctx.job.reason and ctx.search(
            'teuthology.log', CRIMSON_TIERING.pattern, 'tiering features are not supported',
            max_hits=1):
        said = [h for h in ctx.between(max(1, fail.line - 80), fail.line)
                if 'tasks.workunit.' in h.text]
        refused = [h for h in said if CRIMSON_TIERING.search(h.text)]
        later = [h for h in said if refused and h.line > refused[-1].line and 'Error E' in h.text]
        if refused and not later:
            error = refused[-1]
            pool = CRIMSON_TIERING.search(error.text).group(1)
            ran = [h for h in said if h.line < error.line and TRACED.search(h.text)]
            function, command = TRACED.search(ran[-1].text).groups() if ran else ('', '')
            function = function or ''
            script = ctx.facts.get('workunit', '')
            crimson = ctx.search('teuthology.log',
                                 r'select_osd_binary: switching ceph-osd to \S*ceph-osd-crimson',
                                 'select_osd_binary', max_hits=1)
            lead = (f'{function or "the workunit"} ran "{short(command, 80)}"{at(ran[-1])}, '
                    'and the monitor refused it') if ran else \
                'the monitor refused a command of the workunit'
            return done('crimson-pool-tiering-not-supported',
                        f'{lead}{at(error)} with "Error EINVAL: pool \'{pool}\' is a crimson '
                        'pool, tiering features are not supported": the job runs crimson OSDs, '
                        'so its pools are crimson pools, which the monitor will not make part of '
                        f'a cache tier; {script} runs its cache-tiering tests on them anyway, so '
                        'the command failed and the workunit exited with status 22 (EINVAL) '
                        'under set -e',
                        *ran[-1:], error, *crimson,
                        key=f'{script}: crimson pool, tiering features are not supported (EINVAL)',
                        script=ctx.facts.get('script', ''), test=function,
                        command=command_name(command) if command else '', pool=pool,
                        osd_type='crimson')
    # The same refusal in a pytest workunit: a test asked the monitor for a cache tier
    # through mon_command ("osd tier add" and the like) and asserted that it was answered
    # 0, but it was answered -22 (EINVAL), and pytest exited 1. pytest prints only the -22;
    # the monitor's own log says why ("pool '<cache>' is a crimson pool, tiering features
    # are not supported"). rados/test_python.sh runs test_rados.py's tier tests
    # (test_get_pool_base_tier) unless -m deselects the mark tier, as crimson-rados does.
    # The refusal is the cause only where that test is the first that failed: the FAILURES
    # block of pytest's first failed test must show the tier command and then the -22, and
    # the ceph task must have run crimson OSDs. pytest's later failures are named in the
    # sentence, not explained.
    # The header pytest gives each failed test in its FAILURES section; the end of that
    # section; the error line ("E   ...") of a failed test; a line of a test's code that
    # sends an "osd tier" command, with its cache pool; the assertion that it was answered
    # 0 when it was answered -22, as test_rados.py's assertions.eq prints it or a plain
    # assert does; the test's tier mark; the ceph task's switch of ceph-osd to crimson's,
    # or its mon setting that makes every new pool a crimson pool; and the monitor's answer
    # as its own log has it.
    pytest_failed = re.compile(r'tasks\.workunit\.[\w.-]+\.stdout:_{3,} ([\w.\[\]-]+) _{3,}\s*$')
    pytest_summary = re.compile(r'tasks\.workunit\.[\w.-]+\.stdout:=+ short test summary info =+')
    pytest_error = re.compile(r'tasks\.workunit\.[\w.-]+\.stdout:E\s+(\S.*?)\s*$')
    tier_command = re.compile(r'tasks\.workunit\.[\w.-]+\.stdout:.*"prefix":\s*"(osd tier [\w-]+)"'
                              r'(?:.*"tierpool":\s*"([^"]+)")?')
    tier_einval = re.compile(r'tasks\.workunit\.[\w.-]+\.stdout:'
                             r'(?:a = -22, b = 0|E\s+assert -22 == 0)\s*$')
    tier_mark = re.compile(r'tasks\.workunit\.[\w.-]+\.stdout:\s+@pytest\.mark\.tier\s*$')
    crimson_osds = re.compile(r'INFO:tasks\.ceph:(?:select_osd_binary: switching ceph-osd to '
                              r'\S*ceph-osd-crimson|\[mon\] osd pool default crimson = True)')
    mon_tiering = re.compile(r"pool '([^']+)' is a crimson pool, tiering features are not supported")
    tested = [h for h in ctx.search('teuthology.log', pytest_failed.pattern, 'stdout:___',
                                    max_hits=20) if not fail or h.line < fail.line]
    asked = ctx.search('teuthology.log', tier_command.pattern, 'osd tier ',
                       max_hits=20) if tested else []
    refused = ctx.search('teuthology.log', tier_einval.pattern, 'a = -22, b = 0',
                         'assert -22 == 0', max_hits=20) if asked else []
    crimson = ctx.search('teuthology.log', crimson_osds.pattern, 'select_osd_binary',
                         'osd pool default crimson', max_hits=1) if refused else []
    if crimson:
        summary = ctx.search('teuthology.log', pytest_summary.pattern,
                             'short test summary info', max_hits=5)
        last = [h.line for h in summary if h.line > tested[-1].line]
        # Where each failed test's block ends: at the next one's header, or at the summary.
        stops = [h.line for h in tested[1:]] + (last[:1] or [tested[-1].line + 200])
        first = tested[0]
        ran = [h for h in asked if first.line < h.line < stops[0]]
        got = [h for h in refused if first.line < h.line < stops[0]]
        if ran and got and ran[0].line < got[0].line:
            test = pytest_failed.search(first.text).group(1)
            command, pool = tier_command.search(ran[0].text).groups()
            pool = pool or ''
            script = ctx.facts.get('workunit', '')
            progress = (r'tasks\.workunit\.[\w.-]+\.stdout:\S+' +
                        re.escape('::' + test.replace('.', '::')) + r' FAILED\b')
            failed = ctx.search('teuthology.log', progress, test.split('.')[-1], max_hits=1)
            marked = [h for h in ctx.between(first.line, ran[0].line) if tier_mark.search(h.text)]
            replied = ctx.search('remote/*/log/ceph-mon.*.log*', mon_tiering.pattern,
                                 'tiering features are not supported', max_hits=1)
            errors = ctx.search('teuthology.log', pytest_error.pattern, 'stdout:E ',
                                max_hits=40) if len(tested) > 1 else []
            others = []
            for hit, stop in zip(tested[1:], stops[1:]):
                said = [e for e in errors if hit.line < e.line < stop]
                other = pytest_failed.search(hit.text).group(1)
                if said:
                    other = f'{other} ({short(pytest_error.search(said[0].text).group(1), 100)})'
                others.append(other)
            what = f'"{command}" with the cache pool \'{pool}\'' if pool else f'"{command}"'
            reply = ''
            if replied:
                refused_pool = mon_tiering.search(replied[0].text).group(1)
                reply = (f'; the monitor\'s answer{at(replied[0])}: "pool \'{refused_pool}\' '
                         'is a crimson pool, tiering features are not supported"')
            also = (f'. pytest also failed {"; ".join(others)}, which this does not explain'
                    if others else '')
            extra = {'also_failed': ', '.join(pytest_failed.search(h.text).group(1)
                                              for h in tested[1:])} if others else {}
            when_failed = at(failed[0]) if failed else ''
            mark = ' (marked tier)' if marked else ''
            return done('crimson-pool-tiering-not-supported',
                        f'{test}{mark}, the first test of {script} to fail{when_failed}, sent '
                        f'{what} through mon_command and asserted it was answered 0, but it was '
                        f'answered -22 (EINVAL){reply}. The job runs crimson OSDs, so its pools '
                        'are crimson pools, which the monitor will not make part of a cache '
                        f'tier, and {script} runs its tier tests on them anyway{also}',
                        *failed, ran[0], got[0], *replied, crimson[0],
                        key=f'{script}: {test}: crimson pool, tiering features are not '
                            'supported (EINVAL)',
                        script=ctx.facts.get('script', ''), test=test, command=command,
                        pool=pool, osd_type='crimson', **extra)
    # A crimson pool made with pg autoscaling off, where the workunit's check wanted on.
    autoscale_off = crimson_pool_autoscale_off(ctx, fail)
    if autoscale_off is not None:
        return autoscale_off
    if fail and ('status 124' in ctx.job.reason or 'status 124' in fail.text):
        window = ctx.between(max(1, fail.line - 200), fail.line)
        hung = [h for h in window if 'is_pg_clean' in h.text and 'ceph pg' in h.text and 'query' in h.text]
        if not hung:
            hung = ctx.search('teuthology.log', r'is_pg_clean:\s+ceph pg \S+ query', 'is_pg_clean', 'ceph pg')
        if hung:
            return done('ceph-pg-query-hung',
                        f'ceph pg query hung during is_pg_clean{at(hung[0])}',
                        hung[0],
                        key='ceph pg query hung in is_pg_clean',
                        command='ceph pg query')
    not_in_progress = ctx.search(
        'teuthology.log',
        r"didn't become the in progress item",
        "didn't become the in progress item",
    )
    if not_in_progress:
        return done('backfill-prio-not-in-progress',
                    f'TEST_backfill_pool_priority: primary PG did not become '
                    f'the in-progress backfill reservation item{at(not_in_progress[0])}',
                    not_in_progress[0],
                    key='osd-backfill-prio: primary PG not in-progress item',
                    script=ctx.facts.get('script', ''))
    no_such_path = ctx.search(
        'teuthology.log',
        r'No such path /iscsi-targets/\S+/hosts/\S+',
        'No such path /iscsi-targets/',
    )
    if no_such_path:
        return done(
            'iscsi-gwcli-host-not-found',
            f'gwcli reported No such path when configuring target host{at(no_such_path[0])}',
            no_such_path[0],
            key='gwcli: No such path /iscsi-targets/.../hosts/...',
            script=ctx.facts.get('script', ''),
        )
    if ctx.facts.get('workunit', '').startswith('cephtool/test.sh') and 'status 124' in ctx.job.reason:
        bad_caps = ctx.search(
            'teuthology.log',
            r'overall HEALTH_ERR \d+ auth entities have invalid capabilities',
            'auth entities have invalid capabilities',
        )
        if len(bad_caps) >= 2:
            return done('cephtool-hang',
                        f'cephtool/test.sh hung until its timeout killed it (status 124) while the '
                        f'mon kept logging HEALTH_ERR for invalid auth capabilities{at(bad_caps[0])}',
                        bad_caps[0], bad_caps[1],
                        key='cephtool/test.sh hung with AUTH_BAD_CAPS HEALTH_ERR',
                        script=ctx.facts.get('script', ''))
    if ctx.facts.get('workunit', '').startswith('cephtool/test.sh') and 'status 124' not in ctx.job.reason:
        mds_enoent = ctx.search(
            'teuthology.log',
            r'Error ENOENT: problem getting command descriptions from mds\.a',
            'problem getting command descriptions from mds',
        )
        if mds_enoent:
            return done('cephtool-mds-not-configured',
                        f'do_messenger_dump_basics_test ran "ceph tell mds.a messenger dump"'
                        f'{at(mds_enoent[0])} but got Error ENOENT: no MDS is configured in '
                        'the rados/singleton-bluestore suite',
                        mds_enoent[0],
                        key='cephtool/test.sh do_messenger_dump_basics_test: mds.a ENOENT',
                        script=ctx.facts.get('script', ''))
        tmp_foo = ctx.search(
            'teuthology.log',
            r"rm: cannot remove '/tmp/foo': Operation not permitted",
            "cannot remove '/tmp/foo'",
        )
        if tmp_foo:
            return done('cephtool-tmp-foo-rm-not-permitted',
                        f'test_tell_output_file passed its checks but "rm -f /tmp/foo" failed'
                        f'{at(tmp_foo[0])} with Operation not permitted, because the file the '
                        'daemon wrote was not removable by the test user, so the workunit '
                        'exited with status 1 under set -e',
                        tmp_foo[0],
                        key='cephtool/test.sh test_tell_output_file: rm /tmp/foo not permitted',
                        script=ctx.facts.get('script', ''))
        stuck = ctx.search(
            'teuthology.log',
            r'pg \S+ is stuck peering',
            'is stuck peering',
        )
        not_clean = ctx.search(
            'teuthology.log',
            r'ceph-helpers\.sh:\d+: wait_for_clean:\s+return 1',
            'wait_for_clean:', 'return 1',
        )
        if stuck and not_clean and stuck[0].line < not_clean[0].line:
            return done('cephtool-wait-for-clean-pgs-peering',
                        f'wait_for_clean gave up{at(not_clean[0])}: the ceph report it printed '
                        f'listed PGs stuck peering{at(stuck[0])}, so the number of clean PGs '
                        'stopped short of the total and wait_for_clean returned 1, which '
                        'failed the workunit with status 1 under set -e',
                        stuck[0], not_clean[0],
                        key='cephtool/test.sh: wait_for_clean timed out with PGs stuck peering',
                        script=ctx.facts.get('script', ''))
        osd_epoch = ctx.search(
            'teuthology.log',
            r'test_mon_osd:.*\[\[ osd\.',
            'test_mon_osd:  [[',
        )
        if osd_epoch:
            return done('cephtool-osd-epoch-race',
                        f'test_mon_osd compared info_plain and dump_plain from two separate '
                        f'ceph commands{at(osd_epoch[0])}: the OSD map advanced an epoch between '
                        'the calls so their up_thru values differed and the [[ == ]] check '
                        'at test.sh:1656 failed with status 1',
                        osd_epoch[0],
                        key='cephtool/test.sh test_mon_osd: info_plain != dump_plain (epoch race)',
                        script=ctx.facts.get('script', ''))
    dencoder = ctx.search('teuthology.log',
                          r"Error encountered in subprocess\. Command: \['ceph-dencoder'",
                          'Error encountered in subprocess', 'ceph-dencoder')
    if dencoder:
        return done('dencoder-decode-failure',
                    f'test_readable.py ran ceph-dencoder on a ceph-object-corpus object{at(dencoder[0])} '
                    'and it exited with an error: an older decoder rejects corpus objects whose '
                    'min_compat was raised, and the test has no backward-incompat check to skip them',
                    dencoder[0],
                    key='test_readable.py: ceph-dencoder subprocess error',
                    script=ctx.facts.get('script', ''))
    decode_failed = ctx.search('teuthology.log',
                               r'\*\*\*\* failed to decode type \S+ from archive \S+',
                               'failed to decode type', 'from archive')
    if decode_failed:
        return done('dencoder-decode-failure',
                    f'readable.sh could not decode a ceph-object-corpus object with ceph-dencoder'
                    f'{at(decode_failed[0])}: an older decoder rejects corpus objects whose '
                    'encoding version was raised, and the test has no backward-incompat check '
                    'to skip them',
                    decode_failed[0],
                    key='readable.sh: ceph-dencoder failed to decode corpus object',
                    script=ctx.facts.get('script', ''))
    localpool = ctx.search('teuthology.log',
                           r"Error EINVAL: unrecognized config option 'mgr/localpool/subtree'",
                           'unrecognized config option', 'mgr/localpool/subtree')
    if localpool:
        return done('test-localpool-unrecognized-config-option',
                    f'mgr/test_localpool.sh could not set its config{at(localpool[0])}: the mgr '
                    'localpool module was missing from the build, so the option was unrecognized '
                    '(EINVAL)',
                    localpool[0],
                    key='test_localpool.sh: unrecognized config option mgr/localpool/subtree',
                    script=ctx.facts.get('script', ''))
    if ctx.facts.get('workunit', '').startswith('rados/test_librados_build.sh'):
        missing_sep = ctx.search('teuthology.log',
                                 r'Makefile:\d+: \*\*\* missing separator',
                                 'missing separator')
        if missing_sep:
            return done('test-librados-build-git-ceph-com-html',
                        f'test_librados_build.sh ran make on a Makefile downloaded from '
                        f'git.ceph.com that contained HTML instead of Makefile content'
                        f'{at(missing_sep[0])}: make failed with "missing separator" because '
                        'the server returned an HTML error or gateway-timeout page',
                        missing_sep[0],
                        key='test_librados_build.sh: Makefile missing separator (git.ceph.com HTML)',
                        script=ctx.facts.get('script', ''))
    return unknown('none of the failures this node knows')


@node('workunit/unexplained/ceph-pg-query-hung', 'What left ceph pg query without an answer?')
def pg_query_hung(ctx):
    kill = ctx.search('teuthology.log', r'test_pg_scrub:\s+kill_daemons \S+ KILL osd',
                      'test_pg_scrub', 'KILL osd')
    bounded = ctx.search('teuthology.log', r'test_pg_scrub:\s+WAIT_FOR_CLEAN_TIMEOUT=10',
                         'test_pg_scrub', 'WAIT_FOR_CLEAN_TIMEOUT=10')
    if kill and bounded and kill[0].line < bounded[0].line:
        return done('osd-killed-pg-query-no-timeout',
                    f'test_pg_scrub killed its only OSD{at(kill[0])} and ran pg_scrub again with '
                    'the timeouts of #74004, but is_pg_clean runs ceph pg query without a '
                    'timeout, so the query to the dead OSD never returned',
                    kill[0], bounded[0],
                    key='test_pg_scrub: ceph pg query hung after OSD kill',
                    command='ceph pg query')
    return unknown('none of the ceph pg query hangs this node knows')
# learned: 2026-10-30 bob-analyst, from skanta-2026-04-09_03:57:47-rados-wip-bharath16-testing-2026-04-08-1405-distro-default-trial/141123, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-05 Bob, from skanta-2026-10-28_03:11:19-rados-wip-bharath14-testing-20261027.071324-main-distro-default-trial/684984, as qa_triage (bob+files) said
# learned: 2026-11-10 Bob, from lflores-2026-11-10_03:03:20-rados-wip-lflores-testing-3-2026-11-09-2115-distro-default-gibba/738431, as qa_triage (bob+files) said
# learned: 2026-11-16 Bob, from skanta-2026-10-28_03:26:26-rados-wip-bharath28-testing-20261027.075645-squid-distro-default-trial/685166, as a reviewer said
# learned: 2026-11-26 bob-analyst, from skanta-2026-11-22_04:14:32-rados-wip-bharath33-testing-20261121.050659-main-distro-default-trial/780915, as the RADOS wiki reviewers, via qa_triage (bob-analyst) said
# learned: 2026-11-26 bob-analyst, from skanta-2026-11-22_04:14:32-rados-wip-bharath33-testing-20261121.050659-main-distro-default-trial/780911, as the RADOS wiki reviewers, via qa_triage (bob-analyst) said
# learned: 2026-11-30 bob-analyst, from pdonnell-2026-10-18_19:34:31-rados-wip-pdonnell-testing-20261018.171440-main-distro-default-trial/654262, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-12 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844828, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-12 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844675, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844675, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844903, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845316, as Claude Code for aainscow, as the reviewer said
