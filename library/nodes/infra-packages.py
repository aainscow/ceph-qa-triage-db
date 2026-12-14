import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at

# This job and the others in the same run that have this failure.
EXAMPLES = {
    'skanta-2026-06-04_09:53:35-rados-wip-bharath5-testing-2026-06-02-1032-distro-default-trial/263741':
        'infra/packages/epel-mirror-404',
    'skanta-2026-06-04_09:53:35-rados-wip-bharath5-testing-2026-06-02-1032-distro-default-trial/263893':
        'infra/packages/epel-mirror-404',
    'skanta-2026-06-04_09:53:35-rados-wip-bharath5-testing-2026-06-02-1032-distro-default-trial/263901':
        'infra/packages/epel-mirror-404',
    'skanta-2026-05-08_15:13:51-rados-wip-bharath12-testing-2026-05-08-0859-squid-distro-default-trial/199239':
        'infra/packages/machine-shared',
    'yaarit-2026-02-08_02:18:50-rados:cephadm-wip-rocky10-branch-of-the-day-2026-02-06-1770413686-distro-default-trial/39772':
        'infra/packages/appstream-mirror-404',
    'yuriw-2026-12-12_01:25:32-rados-wip-yuri3-testing-20261211.211735-umbrella-distro-default-trial/844764':
        'infra/packages/obsoletes-conflict',
}

# check_lock logs each machine with the job it is locked for.
LOCK = (r"check_lock:machine status is \{'name': '([\w.-]+)'.*'description': '[^']*/(\d+)'")

# dnf's dependency error when a package of one repo obsoletes another that ceph's
# packages need: "Problem: package thrift0.25-0.25.0-2.el9.x86_64 from epel obsoletes
# thrift <= 0.25.0-2.el9 provided by thrift-0.15.0-4.el9.x86_64 from epel". With several
# problems dnf numbers them ("Problem 1:"), or lists the line under one ("  - package").
OBSOLETES = (r'(?:Problem(?: \d+)?: |- )package (\S+) from (\S+) obsoletes (\S+)'
             r'(?: \S+ \S+)? provided by (\S+) from \S+')
# A package of the ceph repo whose requirement nothing installable provides.
NEEDS = (r'- package (\S+) from ceph\S* requires (.+?), '
         r'but none of the providers can be installed')


def package_name(package):
    """A package without its version, release and arch: thrift0.25, librados2."""
    return re.sub(r'-\d.*$', '', package)


@node('infra/packages', 'Why did installing packages fail?')
def infra_packages(ctx):
    epel = ctx.search('teuthology.log',
                      r"Failed to download metadata for repo 'epel'.*Cannot download",
                      "Failed to download metadata for repo 'epel'")
    if epel:
        return done('epel-mirror-404',
                    'the EPEL repo metadata could not be downloaded: all mirrors '
                    'returned 404 for the metadata file' + at(epel[0]),
                    epel[0],
                    key='epel repo metadata: all mirrors 404')
    failed = re.search(r'Command failed on (\w+) ', ctx.job.reason)
    own = ctx.search('teuthology.log', r"^\s+job_id: '(\d+)'", "job_id: '", max_hits=1)
    if failed and own:
        own_id = re.search(r"job_id: '(\d+)'", own[0].text).group(1)
        locks = ctx.search('teuthology.log', LOCK, 'machine status is ', max_hits=10)
        for lock in locks:
            found = re.search(LOCK, lock.text)
            if found.group(1).split('.')[0] == failed.group(1) and found.group(2) != own_id:
                waiting = ctx.search('teuthology.log',
                                     r'Waiting for process with pid \d+ to finish',
                                     'Waiting for process with pid', max_hits=1)
                return done('machine-shared',
                            f'{failed.group(1)}, where the package install failed, was locked '
                            f'for job {found.group(2)}, not for this job: two jobs used the '
                            'machine at once and their package manager runs collided',
                            lock, *waiting,
                            key='package install on a machine locked by another job')
    appstream = ctx.search('teuthology.log',
                           r"Failed to download metadata for repo 'appstream'.*Cannot download",
                           "Failed to download metadata for repo 'appstream'")
    if appstream:
        return done('appstream-mirror-404',
                    'the AppStream repo metadata could not be downloaded: all mirrors '
                    'returned 404 for the metadata file' + at(appstream[0]),
                    appstream[0],
                    key='appstream repo metadata: all mirrors 404')
    obsoletes = ctx.search('teuthology.log', OBSOLETES, ' obsoletes ', max_hits=1)
    required = ctx.search('teuthology.log', NEEDS, ' from ceph', max_hits=10) if obsoletes else []
    if obsoletes and required:
        newer, repo, gone, provider = re.search(OBSOLETES, obsoletes[0].text).groups()
        # The ceph package that needs what the obsoleted package provided, if dnf names it.
        pick = [h for h in required
                if package_name(provider) in re.search(NEEDS, h.text).group(2)] or required
        needer, needed = re.search(NEEDS, pick[0].text).groups()
        return done('obsoletes-conflict',
                    f'dnf could not resolve the packages{at(obsoletes[0])}: {newer} from {repo} '
                    f'obsoletes {provider}, and {needer} from the ceph repo needs {needed}, '
                    'which nothing installable provides any more',
                    obsoletes[0], pick[0],
                    key=f'dnf: {package_name(newer)} from {repo} obsoletes {gone}, '
                        f'needed by {package_name(needer)}',
                    obsoleting=newer, obsoleted=provider, needed_by=needer, needs=needed)
    return unknown('the package install failure is not one this node knows')
# learned: 2026-11-12 bob-analyst, from skanta-2026-05-08_15:13:51-rados-wip-bharath12-testing-2026-05-08-0859-squid-distro-default-trial/199239, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-12 bob-analyst, from yaarit-2026-02-08_02:18:50-rados:cephadm-wip-rocky10-branch-of-the-day-2026-02-06-1770413686-distro-default-trial/39772, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-14 claude-opus, from yuriw-2026-12-12_01:25:32-rados-wip-yuri3-testing-20261211.211735-umbrella-distro-default-trial/844764, as Claude Code for aainscow said
