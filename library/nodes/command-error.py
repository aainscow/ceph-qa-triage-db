import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, failure

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'skanta-2026-10-12_23:32:34-rados-wip-bharath20-testing-20261012.132505-main-distro-default-trial/631076': 'command/error/jerasure-invalid-technique',
    'skanta-2026-10-12_23:32:34-rados-wip-bharath20-testing-20261012.132505-main-distro-default-trial/631306': 'command/error/authtool-type2-key',
    'lflores-2026-08-20_02:51:19-upgrade-wip-umbrella-rc2-distro-default-trial/495501': 'command/error/upgraded-daemon-keyring-malformed',
    'pdonnell-2026-08-26_21:44:10-rados-wip-pdonnell-testing-20260826.182613-umbrella-distro-default-trial/517073': 'command/error/runc-mountpoint-moved',
    'skanta-2026-06-04_09:53:35-rados-wip-bharath5-testing-2026-06-02-1032-distro-default-trial/263770': 'command/error/zap-device-missing',
    'lflores-2026-03-10_15:30:45-upgrade-wip-rocky10-branch-of-the-day-2026-03-04-1772633736-66244-revert-distro-default-trial/98366': 'command/error/mgr-modules-not-loaded',
    'nmordech-2026-03-17_06:34:53-upgrade-wip-rocky10-branch-of-the-day-2026-03-16-1773712510-distro-default-trial/104084': 'command/error/mgr-modules-not-loaded',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845046': 'command/error/crimson-pool-ec-optimizations-unsupported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844687': 'command/error/crimson-pool-ec-optimizations-unsupported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844979': 'command/error/crimson-pool-ec-optimizations-unsupported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845028': 'command/error/crimson-pool-ec-optimizations-unsupported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845275': 'command/error/crimson-pool-ec-optimizations-unsupported',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845139': 'command/error/osd-device-not-listed',
}

# A crimson pool's erasure coding is always optimized: for a crimson pool,
# OSDMonitor::prepare_new_pool() enables EC optimizations and fails the create if it
# cannot, where a classic pool falls back to an unoptimized one without an error. It
# cannot when the profile's plugin or technique has no optimized support (shec, lrc, clay,
# jerasure other than reed_sol_van), or when its stripe_unit is not a multiple of 4096.
EC_REFUSED = re.compile(r'Error EINVAL: (stripe_unit must be divisible by \d+ to enable ec '
                        r'optimizations|ec optimizations not currently supported for pool '
                        r'profile)')
# What shows the job's pools and OSDs are crimson: the mon option that makes every new
# pool a crimson pool (in the job's config, or as the ceph task writes it), and the ceph
# task's switch of the ceph-osd binary.
CRIMSON_POOLS = r'osd[ _]pool[ _]default[ _]crimson\W+[Tt]rue\b'
CRIMSON_OSD = r'select_osd_binary: switching ceph-osd to \S*ceph-osd-crimson'
# osd pool create <pool> [<pg_num> [<pgp_num>]] erasure [<profile>]
EC_POOL_CREATE = re.compile(r'\bosd pool create (\S+)(?:\s+\d+)*\s+erasure\b'
                            r'(?:\s+(\w[\w.-]*))?')


def crimson_ec_refused(ctx, refusal):
    """done if the monitor refused the failed 'osd pool create' because the job's pools
    are crimson pools, whose erasure coding must be optimized, and the profile cannot be;
    None otherwise."""
    fail = failure(ctx)
    host = ctx.facts.get('host', '')
    said = [h for h in ctx.search('teuthology.log', r'\.stderr:' + EC_REFUSED.pattern,
                                  'ec optimizations not currently supported',
                                  'to enable ec optimizations', max_hits=20)
            if not fail or h.line < fail.line]
    mine = [h for h in said if host and f'.{host}.stderr:' in h.text] or said
    if not mine:
        return None
    error = mine[-1]
    pools = [h for h in ctx.search('teuthology.log', CRIMSON_POOLS, 'osd pool default crimson',
                                   'osd_pool_default_crimson', max_hits=1)
             if h.line < error.line]
    osds = [h for h in ctx.search('teuthology.log', CRIMSON_OSD, 'select_osd_binary',
                                  max_hits=1) if h.line < error.line]
    if not pools and not osds:
        return None
    created = EC_POOL_CREATE.search(ctx.job.reason) or \
        EC_POOL_CREATE.search(ctx.facts.get('command', ''))
    pool = created.group(1) if created else ''
    profile = (created.group(2) or '') if created else ''
    ran = [h for h in ctx.search('teuthology.log',
                                 r':> .*\bosd pool create ' + re.escape(pool) + r'(?:\s|$)',
                                 'osd pool create ' + pool, max_hits=20)
           if h.line < error.line][-1:] if pool else []
    made = [h for h in ctx.search('teuthology.log',
                                  r'osd erasure-code-profile set ' + re.escape(profile)
                                  + r' .*\bplugin=[\w.-]+',
                                  'erasure-code-profile set ' + profile, max_hits=20)
            if h.line < error.line][-1:] if profile else []
    settings = made[0].text if made else ''
    uses = ' '.join(m.group(0) for m in
                    re.finditer(r'\b(?:plugin|technique|stripe_unit)=[\w.-]+', settings))
    named = f'profile {profile}' if profile else 'the profile'
    if made:
        named += f' (set{at(made[0])}' + (f', with {uses}' if uses else '') + ')'
    facts = {'osd_type': 'crimson', 'pool': pool, 'profile': profile}
    plugin = re.search(r'\bplugin=([\w.-]+)', settings)
    facts['plugin'] = plugin.group(1) if plugin else ''
    technique = re.search(r'\btechnique=([\w.-]+)', settings)
    if technique:
        facts['technique'] = technique.group(1)
    if refusal.group(1).startswith('stripe_unit'):
        facts['refused'] = 'stripe_unit'
        stripe = re.search(r'\bstripe_unit=([\w.-]+)', settings)
        if stripe:
            facts['stripe_unit'] = stripe.group(1)
        why = ('EC optimizations need a stripe_unit that is a multiple of 4096, and that of '
               f'{named} is not')
        key = 'osd pool create: crimson pool, EC stripe_unit not a multiple of 4096 refused'
    else:
        facts['refused'] = 'plugin'
        why = (f'{named} names a plugin or technique that has no EC optimizations (shec, '
               'lrc, clay, and jerasure other than reed_sol_van have none)')
        key = 'osd pool create: crimson pool, EC profile without ec optimizations refused'
    shown = []
    if pools:
        shown.append('the mon has osd pool default crimson = true')
    if osds:
        shown.append(f'ceph-osd was switched to ceph-osd-crimson{at(osds[0])}')
    crimson = ' and '.join(shown)
    of_pool = f' {pool}' if pool else ''
    return done('crimson-pool-ec-optimizations-unsupported',
                f'the mon refused to create the erasure-coded pool{of_pool}{at(error)} with '
                f'"{refusal.group(0)}": the job runs crimson OSDs ({crimson}), so every pool '
                'it creates is a crimson pool, whose erasure coding the mon always optimizes '
                '(a classic pool falls back to an unoptimized one without an error); '
                f'{why}. The job pairs crimson OSDs with an EC profile that only classic OSDs '
                'can use',
                error, *ran, *made, *pools, *osds,
                key=key, **facts)


@node('command/error', 'What is behind the command error?')
def command_error(ctx):
    command = ctx.facts.get('command', '')
    error = ctx.facts.get('error', '')
    if command.startswith('ceph osd erasure-code-profile set'):
        found = re.search(r'technique=(\S+) is not a valid coding technique', error)
        if found:
            technique = found.group(1)
            used = ctx.search('teuthology.log',
                              r'erasure-code-profile set .*plugin=jerasure .*technique='
                              + re.escape(technique) + r'(?:\s|\'|$)',
                              'plugin=jerasure', 'erasure-code-profile set')
            said = ctx.search('teuthology.log',
                              r'stderr:Error ENOENT: technique=' + re.escape(technique)
                              + r' is not a valid coding technique',
                              'is not a valid coding technique')
            if used and said:
                return done('jerasure-invalid-technique',
                            f'the erasure-code profile was set with plugin=jerasure and '
                            f'technique={technique}{at(used[0])}, which the jerasure plugin '
                            'does not accept (it takes reed_sol_van, reed_sol_r6_op, '
                            'cauchy_orig, cauchy_good, liberation, blaum_roth, liber8tion), '
                            'so the mon refused it with ENOENT: the qa profile yaml names '
                            'a technique that only another plugin (isa) has',
                            used[0], said[0],
                            key=f'jerasure profile: technique={technique} is not valid',
                            technique=technique)
    # Crimson pools: the mon refuses an EC pool whose profile cannot have EC optimizations
    # (its plugin or technique has none, or its stripe_unit is not a multiple of 4096).
    refusal = EC_REFUSED.search(error)
    if 'osd pool create' in command and refusal:
        refused = crimson_ec_refused(ctx, refusal)
        if refused:
            return refused
    # rados/cephadm/osds rm-zap-*: "ceph device ls" linked no device to the OSD, so the
    # script's DEVID, HOST and DEV were empty and the zap ran with no host and path.
    if error.startswith('Error EINVAL: invalid command'):
        refused = ctx.search('teuthology.log',
                             r'stderr:Invalid command: missing required parameter hostname',
                             'missing required parameter hostname')
        zap = ctx.search('teuthology.log', r'stderr:\+ ceph orch device zap\s+--force\s*$',
                         '+ ceph orch device zap') if refused else []
        empty = ctx.search('teuthology.log', r'stderr:\+ DEVID=\s*$', '+ DEVID=') \
            if zap else []
        if empty and empty[0].line < zap[0].line < refused[0].line:
            looked = ctx.search('teuthology.log', r'stderr:\+\+ grep (osd\.\d+)\s*$',
                                '++ grep osd.', max_hits=1)
            found = re.search(r'grep (osd\.\d+)', looked[0].text) if looked else None
            osd = found.group(1) if found else 'the OSD'
            crimson = ctx.search('teuthology.log',
                                 r'\bosd_type: crimson\b|'
                                 r'osd[ _]pool[ _]default[ _]crimson\W+[Tt]rue\b',
                                 'osd_type: crimson', 'osd pool default crimson',
                                 'osd_pool_default_crimson', max_hits=1)
            why = ('; the job runs crimson OSDs (osd_type: crimson), which send no devices '
                   'or device_ids in their boot metadata, so the mgr links them to no '
                   'device') if crimson else ''
            return done('osd-device-not-listed',
                        f'"ceph device ls | grep {osd}" found no device for {osd}'
                        f'{at(empty[0])} (DEVID was empty, so HOST and DEV were empty too), so '
                        'the test ran "ceph orch device zap --force" with no host and path'
                        f'{at(zap[0])}, which the mgr refused: "Invalid command: missing '
                        'required parameter hostname"' + why,
                        empty[0], zap[0], refused[0], *crimson[:1],
                        key='ceph device ls: no device for the OSD, so orch device zap ran '
                            'without host and path' + (' (crimson OSDs)' if crimson else ''),
                        osd=osd, **({'osd_type': 'crimson'} if crimson else {}))
    if command.startswith('ceph-authtool') and error.startswith('error reading file'):
        typed = ctx.search('teuthology.log', r'key = Ag[A-Za-z0-9+/]{40,}', 'key = Ag')
        if typed:
            return done('authtool-type2-key',
                        f'ceph-authtool could not read the keyring{at(typed[0])}: it holds a '
                        'type-2 (aes256k) key, which the old release installed on the client '
                        'host cannot parse, because the cluster was set up with '
                        'client_key_type aes',
                        typed[0],
                        key='ceph-authtool: keyring has a type-2 key')
    # Tentacle images: malformed keyring causes upgrade to pause; checked before mgr-modules-not-loaded.
    if 'upgrade already in progress' in error and re.search(r'--image \S+:tentacle\b', command):
        paused = ctx.search('teuthology.log', r'Upgrade: Paused due to (UPGRADE_[A-Z_]+)',
                            'Upgrade: Paused due to')
        malformed = ctx.search('teuthology.log',
                               r'auth: error parsing file (\S+/keyring): error setting modifier '
                               r'for \[([^\]]+)\] type=key val=Ag\S*: Malformed input',
                               'Malformed input')
        if paused and malformed:
            reason = re.search(r'Paused due to (UPGRADE_[A-Z_]+)', paused[0].text).group(1)
            found = re.search(r'error parsing file (\S+/keyring): error setting modifier '
                              r'for \[([^\]]+)\]', malformed[0].text)
            keyring, entity = found.group(1), found.group(2)
            kind = entity.split('.')[0]
            return done('upgraded-daemon-keyring-malformed',
                        f'{entity}, redeployed on the new image, could not parse its keyring '
                        f'{keyring}{at(malformed[0])}: it holds a type-2 (aes256k) key that '
                        'tentacle wrote and the new release reads as malformed input, '
                        f'so the daemon did not start and the upgrade paused with {reason}'
                        f'{at(paused[0])}; the next "ceph orch upgrade start" with '
                        '--daemon-types was then refused because that upgrade was still '
                        'in progress',
                        malformed[0], paused[0],
                        key=f'upgrade paused: {kind} cannot parse the type-2 key in its keyring',
                        entity=entity, paused=reason)
    # Squid or tentacle images: mgr module not loaded just after a mgr restart.
    if 'upgrade already in progress' in error and re.search(r'--image \S+:(squid|tentacle)\b', command):
        unloaded = ctx.search('teuthology.log',
                              r"Module '([a-z_]+)' is not enabled/loaded \(required by command "
                              r"'orch upgrade [a-z]+'\)",
                              'is not enabled/loaded')
        paused = ctx.search('teuthology.log', r'Upgrade: Paused due to (UPGRADE_[A-Z_]+)',
                            'Upgrade: Paused due to')
        malformed = ctx.search('teuthology.log',
                               r'auth: error parsing file \S+/keyring: error setting modifier '
                               r'for \[[^\]]+\] type=key val=Ag\S*: Malformed input',
                               'Malformed input')
        if unloaded and not paused and not malformed:
            module = re.search(r"Module '([a-z_]+)'", unloaded[0].text).group(1)
            return done('mgr-modules-not-loaded',
                        f'"ceph orch upgrade status" failed{at(unloaded[0])} because the mgr '
                        f'that had just restarted had not loaded its {module} module yet '
                        '("is not enabled/loaded"), so the wait loop took the upgrade to be '
                        'over; the next "ceph orch upgrade start" with --daemon-types was then '
                        'refused because the mgr upgrade was still in progress: the mgr '
                        'advertises itself as active before its modules have loaded',
                        unloaded[0],
                        key='orch upgrade status: mgr module not loaded just after a mgr restart',
                        module=module)
    if error.startswith('docker: Error response from daemon') and 'runc create failed' in error:
        moved = ctx.search('teuthology.log',
                           r'error mounting "(\S+)" to rootfs at "(\S+)": reopen mountpoint '
                           r'after mount: mountpoint "\S+" was moved while re-opening',
                           'was moved while re-opening')
        if moved:
            found = re.search(r'error mounting "(\S+)" to rootfs at "(\S+)"', moved[0].text)
            target = found.group(2)
            return done('runc-mountpoint-moved',
                        f'docker could not start the container{at(moved[0])}: runc failed '
                        f'to bind-mount the daemon config over {target} ("reopen mountpoint '
                        'after mount: mountpoint was moved while re-opening"), so the '
                        'cephadm shell exited with docker\'s status 125 before any ceph '
                        'command ran: a mount race in the container runtime on the host',
                        moved[0],
                        key=f'runc: mountpoint {target} was moved while re-opening',
                        target=target)
    if command.startswith('cephadm ') and ' ceph-volume ' in command + ' ' \
            and error.startswith('RuntimeError: Failed command'):
        missing = ctx.search('teuthology.log',
                             r'stderr RuntimeError: (/dev/mapper/ceph--\S+) not found\.',
                             'not found.')
        listing = ctx.search('teuthology.log',
                             r'block\[1\] = UdevData\(block\[1\]\)\.preferred_block_path',
                             'UdevData(block[1])')
        if missing and listing:
            return done('zap-device-missing',
                        f'ceph-volume crashed while listing devices{at(missing[0])}: its '
                        'device scan raised "RuntimeError: /dev/mapper/ceph--... not found" for '
                        'a logical volume whose device-mapper node had vanished (it was being '
                        'deactivated), so the "lvm zap" of the OSD disk exited 1 before '
                        'zapping anything',
                        missing[0], listing[0],
                        key='ceph-volume: device scan found /dev/mapper/ceph-* missing')
    return unknown('none of the command errors this node knows')
# learned: 2026-10-30 bob-analyst, from nmordech-2026-03-17_06:34:53-upgrade-wip-rocky10-branch-of-the-day-2026-03-16-1773712510-distro-default-trial/104084, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845046, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845139, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845046, as Claude Code for aainscow, as the reviewer said
