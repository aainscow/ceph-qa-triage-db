import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, failure, short

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'jayaprakash-2026-04-20_13:52:18-rados-wip-jaya-bs-testing-20-04-2026-distro-default-trial/164518': 'workunit/set-e/test-repos-add-repo-metadata-404',
    'skanta-2026-07-12_15:01:05-rados-wip-bharath4-testing-2026-07-09-1342-distro-default-trial/358483': 'workunit/set-e/test-repos-add-repo-gpg-404',
    'skanta-2026-05-07_14:11:34-rados-wip-bharath15-testing-2026-05-07-0507-distro-default-trial/197877': 'workunit/set-e/rbd-lock-mode-exclusive-transient',
    'yuriw-2026-07-28_17:11:12-rados-wip-yuri3-testing-20260728.135610-main-distro-default-trial/406311': 'workunit/set-e/test-repos-add-repo-shaman-http-error',
    'lflores-2026-01-26_23:21:06-rados-wip-yuri12-testing-2026-01-22-2045-distro-default-trial/19083': 'workunit/set-e/fusermount-missing',
    'skanta-2026-11-03_06:27:24-rados-wip-bharath11-testing-20261028.083425-main-distro-default-trial/707131': 'workunit/set-e/cephadm-release-mismatch',
    'skanta-2026-11-22_04:19:22-rados-wip-bharath34-testing-20261121.051311-main-distro-default-trial/780946': 'workunit/set-e/librados-build-libstdcxx-symbols-missing',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845199': 'workunit/set-e/crimson-pool-ec-optimizations-unsupported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845101': 'workunit/set-e/crimson-pool-autoscale-mode-not-off',
}


# A crimson pool's erasure coding is always optimized: for a crimson pool,
# OSDMonitor::prepare_new_pool() enables EC optimizations and fails the create if it
# cannot, where a classic pool falls back to an unoptimized one without an error. It
# cannot when the profile's stripe_unit is not a multiple of 4096, or when its plugin or
# technique has no optimized support (shec, lrc, clay, jerasure other than reed_sol_van).
EC_REFUSED = re.compile(r'Error EINVAL: (stripe_unit must be divisible by \d+ to enable ec '
                        r'optimizations|ec optimizations not currently supported for pool '
                        r'profile)')
# A command the workunit traced with set -x: + command.
XTRACE = re.compile(r'tasks\.workunit\.[\w.-]+\.stderr:\++ (.+)')
# osd pool create <pool> [<pg_num> [<pgp_num>]] erasure [<profile>]
POOL_CREATE = re.compile(r'\bosd pool create (\S+)(?:\s+\d+)*\s+erasure\b(?:\s+(\w[\w.-]*))?')
# What shows the job's OSDs and pools are crimson: the ceph task's switch of the ceph-osd
# binary, and the mon option that makes every new pool a crimson pool.
CRIMSON_OSD = r'select_osd_binary: switching ceph-osd to \S*ceph-osd-crimson'
CRIMSON_POOLS = (r'\[mon\] osd pool default crimson = [Tt]rue\b|'
                 r'\bosd_pool_default_crimson\W+[Tt]rue\b')

# A crimson pool cannot change its pg_num or pgp_num (crimson neither splits nor merges
# PGs), so the monitor creates crimson pools with pg autoscaling off, and refuses an
# 'osd pool create' that asks for another autoscale mode, such as --autoscale_mode=on.
AUTOSCALE_REFUSED = re.compile(r"Error EINVAL: crimson-osd does not support changing pg_num "
                               r"or pgp_num, pg_autoscale_mode must be set to '?off'?")
# The autoscale mode an 'osd pool create' asks for: --autoscale_mode=on, --autoscale-mode warn.
AUTOSCALE_MODE = re.compile(r'--(?:pg[_-])?autoscale[_-]mode[= ]+(\w+)')
POOL_NAME = re.compile(r'\bosd pool create (\S+)')


def crimson_ec_refused(ctx):
    """done if the workunit's last error was the monitor refusing to create an
    erasure-coded pool that could not have EC optimizations, in a job whose OSDs or
    pools the log shows to be crimson; None otherwise."""
    refusal = EC_REFUSED.search(ctx.facts.get('error', ''))
    fail = failure(ctx)
    if not refusal or not fail or 'osd pool create' not in ctx.facts.get('command', ''):
        return None
    said = [h for h in ctx.between(max(1, fail.line - 80), fail.line)
            if 'tasks.workunit.' in h.text]
    refused = [h for h in said if EC_REFUSED.search(h.text)]
    if not refused:
        return None
    error = refused[-1]
    ran = [h for h in said if h.line < error.line and 'osd pool create' in h.text
           and XTRACE.search(h.text)]
    osds = [h for h in ctx.search('teuthology.log', CRIMSON_OSD, 'select_osd_binary',
                                  max_hits=1) if h.line < error.line]
    pools = [h for h in ctx.search('teuthology.log', CRIMSON_POOLS,
                                   '[mon] osd pool default crimson',
                                   'osd_pool_default_crimson', max_hits=1)
             if h.line < error.line]
    if not ran or not (osds or pools):
        return None
    command = XTRACE.search(ran[-1].text).group(1)
    created = POOL_CREATE.search(command)
    pool = created.group(1) if created else ''
    profile = (created.group(2) or '') if created else ''
    made = []
    if profile:
        made = [h for h in ctx.search('teuthology.log',
                                      r'stderr:\++ .*\bosd erasure-code-profile set '
                                      + re.escape(profile) + r'(?:\s|$)',
                                      'erasure-code-profile set', max_hits=20)
                if h.line < ran[-1].line][-1:]
    settings = made[0].text if made else ''
    named = f'profile {profile}' if profile else 'the profile'
    if made:
        named += f' (set{at(made[0])})'
    facts = {'osd_type': 'crimson', 'pool': pool, 'profile': profile}
    if refusal.group(1).startswith('stripe_unit'):
        facts['refused'] = 'stripe_unit'
        stripe = re.search(r'\bstripe_unit=(\S+)', settings)
        if stripe:
            facts['stripe_unit'] = stripe.group(1)
            why = ('EC optimizations need a stripe_unit that is a multiple of 4096, and '
                   f'{named} has stripe_unit={stripe.group(1)}')
        else:
            why = ('EC optimizations need a stripe_unit that is a multiple of 4096, and '
                   f'that of {named} is not')
    else:
        facts['refused'] = 'plugin'
        uses = ' '.join(m.group(0) for m in
                        re.finditer(r'\b(?:plugin|technique)=[\w.-]+', settings))
        plugin = re.search(r'\bplugin=([\w.-]+)', settings)
        if plugin:
            facts['plugin'] = plugin.group(1)
        listed = f', with {uses},' if uses else ''
        why = (f'{named}{listed} names a plugin or technique that has no EC optimizations '
               '(shec, lrc, clay, and jerasure other than reed_sol_van have none)')
    shown = []
    if osds:
        shown.append(f'ceph-osd was switched to ceph-osd-crimson{at(osds[0])}')
    if pools:
        shown.append('the mon has osd pool default crimson = true')
    crimson = ' and '.join(shown)
    script = ctx.facts.get('script', '')
    return done('crimson-pool-ec-optimizations-unsupported',
                f'{script} ran "{short(command, 120)}"{at(ran[-1])}, and the monitor refused '
                f'it{at(error)} with "{refusal.group(0)}": the job runs crimson OSDs '
                f'({crimson}), so the pool is a crimson pool, whose erasure coding the monitor '
                'always optimizes (a classic pool would fall back to an unoptimized one); '
                f'{why}. The workunit asks for an EC pool that only classic OSDs can have, so '
                'it failed under set -e',
                error, ran[-1], *made, *osds, *pools,
                key=f'{script}: crimson EC pool create refused: {refusal.group(1)}',
                script=script, **facts)


def crimson_autoscale_refused(ctx):
    """done if the workunit ended on the monitor refusing to create a pool with a pg
    autoscale mode other than off, in a job whose OSDs or pools the log shows to be
    crimson; None otherwise."""
    fail = failure(ctx)
    if not fail or not AUTOSCALE_REFUSED.search(ctx.facts.get('error', '')):
        return None
    said = [h for h in ctx.between(max(1, fail.line - 80), fail.line)
            if 'tasks.workunit.' in h.text]
    refused = [h for h in said if AUTOSCALE_REFUSED.search(h.text)]
    if not refused:
        return None
    error = refused[-1]
    traced = [h for h in said if XTRACE.search(h.text)]
    ran = [h for h in traced if h.line < error.line]
    if not ran:
        return None
    command = XTRACE.search(ran[-1].text).group(1)
    if 'osd pool create' not in command:
        return None
    # The refused create ended the script: nothing was traced after it, or else (a trap
    # that ran on exit) the workunit exited with the refusal's EINVAL, 22. A script that
    # went on after the refusal, as mon/pg_autoscaler.sh does, failed on something else.
    later = [h for h in traced if h.line > error.line]
    if later and not re.search(r'\bwith status 22\b', ctx.job.reason):
        return None
    osds = [h for h in ctx.search('teuthology.log', CRIMSON_OSD, 'select_osd_binary',
                                  max_hits=1) if h.line < error.line]
    pools = [h for h in ctx.search('teuthology.log', CRIMSON_POOLS,
                                   '[mon] osd pool default crimson',
                                   'osd_pool_default_crimson', max_hits=1)
             if h.line < error.line]
    if not (osds or pools):
        return None
    created = POOL_NAME.search(command)
    pool = created.group(1) if created else ''
    asked = AUTOSCALE_MODE.search(command)
    mode = asked.group(1) if asked else ''
    wanted = f'pg autoscaling {mode}' if mode else 'a pg autoscale mode other than off'
    shown = []
    if osds:
        shown.append(f'ceph-osd was switched to ceph-osd-crimson{at(osds[0])}')
    if pools:
        shown.append('the mon has osd pool default crimson = true')
    crimson = ' and '.join(shown)
    script = ctx.facts.get('script', '')
    facts = {'osd_type': 'crimson', 'pool': pool}
    if mode:
        facts['autoscale_mode'] = mode
    refusal = AUTOSCALE_REFUSED.search(error.text).group(0)
    return done('crimson-pool-autoscale-mode-not-off',
                f'{script} ran "{short(command, 120)}"{at(ran[-1])}, asking for {wanted}, and '
                f'the monitor refused it{at(error)} with "{refusal}": the job runs crimson OSDs '
                f'({crimson}), so every pool it creates is a crimson pool. Crimson cannot change '
                "a pool's pg_num or pgp_num, so the monitor creates crimson pools with pg "
                'autoscaling off and refuses any other mode at create. The workunit needs pg '
                'autoscaling, which only classic OSDs have, so it failed under set -e',
                error, ran[-1], *osds, *pools,
                key=f'{script}: crimson pool create refused: pg_autoscale_mode must be off',
                script=script, **facts)


@node('workunit/set-e', 'Why did the command fail?')
def workunit_set_e(ctx):
    refused = crimson_ec_refused(ctx)
    if refused is not None:
        return refused
    refused = crimson_autoscale_refused(ctx)
    if refused is not None:
        return refused
    if ctx.facts.get('script', '').startswith('cephadm/test_cephadm.sh'):
        release_mismatch = ctx.search(
            'teuthology.log',
            r'Container release \S+ != cephadm release \S+',
            'Container release', 'cephadm release',
        )
        if release_mismatch:
            return done(
                'cephadm-release-mismatch',
                f'test_cephadm.sh failed{at(release_mismatch[0])}: cephadm bootstrap refused '
                'because the container image release does not match the cephadm binary release',
                release_mismatch[0],
                key='test_cephadm.sh: Container release != cephadm release',
                script=ctx.facts.get('script', ''),
            )
        io_flusher = ctx.search(
            'teuthology.log',
            r'ganesha\.nfsd.*FATAL :Failed to PR_SET_IO_FLUSHER with EPERM',
            'Failed to PR_SET_IO_FLUSHER with EPERM',
        )
        if io_flusher:
            return done(
                'ganesha-io-flusher-eperm',
                f'test_cephadm.sh deployed nfs.a but ganesha.nfsd exited immediately'
                f'{at(io_flusher[0])}: on Rocky 10 the container lacks CAP_SYS_ADMIN so '
                'prctl(PR_SET_IO_FLUSHER) returns EPERM, and ganesha treats it as fatal '
                'because allow_set_io_flusher_fail was not set in samples/nfs.json; '
                'the script hit set -e on the cephadm log dump of the crashed service',
                io_flusher[0],
                key='test_cephadm.sh: ganesha Failed to PR_SET_IO_FLUSHER with EPERM',
                script=ctx.facts.get('script', ''),
            )
        nfs_v3_tcp = ctx.search(
            'teuthology.log',
            r'ganesha\.nfsd.*__Register_program :DISP :MAJ :Cannot register NFS V3 on TCP',
            'Cannot register NFS V3 on TCP',
        )
        if nfs_v3_tcp:
            return done(
                'ganesha-nfsv3-tcp-register',
                f'test_cephadm.sh deployed nfs.a but ganesha.nfsd could not register '
                f'NFS V3 on TCP{at(nfs_v3_tcp[0])}: no rpcbind/portmapper was running on Rocky 10; '
                'the script hit set -e on the cephadm log dump of the crashed service',
                nfs_v3_tcp[0],
                key='test_cephadm.sh: ganesha Cannot register NFS V3 on TCP',
                script=ctx.facts.get('script', ''),
            )
        nfs_v3_udp = ctx.search(
            'teuthology.log',
            r'ganesha\.nfsd.*__Register_program :DISP :MAJ :Cannot register NFS V3 on UDP',
            'Cannot register NFS V3 on UDP',
        )
        if nfs_v3_udp:
            return done(
                'ganesha-nfsv3-udp-register',
                f'test_cephadm.sh deployed nfs.a but ganesha.nfsd could not register '
                f'NFS V3 on UDP{at(nfs_v3_udp[0])}: no portmapper (rpcbind) was running; '
                'the script hit set -e on the cephadm log dump of the crashed service',
                nfs_v3_udp[0],
                key='test_cephadm.sh: ganesha Cannot register NFS V3 on UDP',
                script=ctx.facts.get('script', ''),
            )
    if ctx.facts.get('script', '').startswith('cephadm/test_repos.sh'):
        shaman_error = ctx.search(
            'teuthology.log',
            r'HTTP Error \d+.*shaman\.ceph\.com',
            'shaman.ceph.com',
        )
        if shaman_error:
            return done(
                'test-repos-add-repo-shaman-http-error',
                f'test_repos.sh failed{at(shaman_error[0])}: cephadm add-repo could not '
                'contact shaman.ceph.com and received an HTTP error (transient infra problem)',
                shaman_error[0],
                key='test_repos.sh: shaman.ceph.com HTTP error',
                script=ctx.facts.get('script', ''),
            )
        gpg_404 = ctx.search(
            'teuthology.log',
            r'failed to fetch GPG repo key from https://download\.ceph\.com/keys/release\.gpg: HTTP Error 404: Not Found',
            'failed to fetch GPG repo key', 'release.gpg',
        )
        if gpg_404:
            return done(
                'test-repos-add-repo-gpg-404',
                f'test_repos.sh failed{at(gpg_404[0])}: cephadm add-repo failed because '
                'download.ceph.com/keys/release.gpg returned HTTP 404 (the file was missing from the server)',
                gpg_404[0],
                key='test_repos.sh: release.gpg 404 from download.ceph.com',
                script=ctx.facts.get('script', ''),
            )
        metadata_404 = ctx.search(
            'teuthology.log',
            r"unable to fetch repo metadata: <HTTPError 404: 'Not Found'>",
            'unable to fetch repo metadata',
        )
        failed = ctx.search(
            'teuthology.log',
            r'Error: failed to fetch repository metadata\. please check the provided parameters are correct',
            'failed to fetch repository metadata',
        )
        if metadata_404 and failed:
            return done(
                'test-repos-add-repo-metadata-404',
                f'test_repos.sh failed{at(metadata_404[0])}: cephadm add-repo could not fetch the '
                'repository metadata (repomd.xml) from download.ceph.com, which returned HTTP 404 '
                'because the requested release is not published for this distro',
                metadata_404[0], failed[0],
                key='test_repos.sh: add-repo repository metadata 404',
                script=ctx.facts.get('script', ''),
            )
    if ctx.facts.get('script', '').startswith('rbd/test_librbd_python.sh'):
        imported = ctx.search(
            'teuthology.log',
            r"ImportError: cannot import name 'RBD_LOCK_MODE_EXCLUSIVE_TRANSIENT' from 'rbd'",
            'RBD_LOCK_MODE_EXCLUSIVE_TRANSIENT',
        )
        if imported:
            return done(
                'rbd-lock-mode-exclusive-transient',
                f'test_librbd_python.sh failed{at(imported[0])}: pytest could not import test_rbd.py '
                "because 'rbd' does not define 'RBD_LOCK_MODE_EXCLUSIVE_TRANSIENT'",
                imported[0],
                key="test_librbd_python.sh: cannot import 'RBD_LOCK_MODE_EXCLUSIVE_TRANSIENT' from 'rbd'",
                script=ctx.facts.get('script', ''),
            )
    if ctx.facts.get('script', '').startswith('objectstore/test_fuse.sh'):
        missing = ctx.search(
            'teuthology.log',
            r'objectstore/test_fuse\.sh: line \d+: fusermount: command not found',
            'fusermount: command not found',
        )
        if missing:
            return done(
                'fusermount-missing',
                f'test_fuse.sh failed{at(missing[0])}: its final `fusermount -u` found no '
                'fusermount on the test node (the fuse package was not installed), so the '
                'script exited 127; the earlier rmdir error is one the script expects',
                missing[0],
                key='test_fuse.sh: fusermount: command not found',
                script=ctx.facts.get('script', ''),
            )
    if ctx.facts.get('script', '').startswith('rados/test_librados_build.sh'):
        symbols = ctx.search(
            'teuthology.log',
            r'librados\.so: undefined reference to .*@(?:GLIBCXX|CXXABI)_\d',
            'librados.so: undefined reference',
        )
        gcc11 = ctx.search(
            'teuthology.log',
            r'update-alternatives --install /usr/bin/g\+\+ g\+\+ /usr/bin/g\+\+-11',
            'update-alternatives --install /usr/bin/g++',
        )
        if symbols and gcc11:
            return done(
                'librados-build-libstdcxx-symbols-missing',
                f'test_librados_build.sh failed to link{at(symbols[0])}: the script made g++-11 '
                'the default compiler, and its libstdc++ lacks the GLIBCXX/CXXABI symbols '
                'that the distro librados.so (built with a newer toolchain, as on Ubuntu 26.04) '
                'needs, so ld could not resolve them',
                symbols[0], gcc11[0],
                key='test_librados_build.sh: librados.so undefined reference to GLIBCXX/CXXABI symbols',
                script=ctx.facts.get('script', ''),
            )
    return unknown('none of the failures this node knows')
# learned: 2026-10-30 bob-analyst, from skanta-2026-04-09_03:57:47-rados-wip-bharath16-testing-2026-04-08-1405-distro-default-trial/141123, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-05 Bob, from skanta-2026-11-03_06:27:24-rados-wip-bharath11-testing-20261028.083425-main-distro-default-trial/707131, as qa_triage (bob+files) said
# learned: 2026-11-24 bob-analyst, from skanta-2026-11-22_04:19:22-rados-wip-bharath34-testing-20261121.051311-main-distro-default-trial/780946, as the RADOS wiki reviewers, via qa_triage (bob-analyst) said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845199, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845101, as Claude Code for aainscow, as the reviewer said
