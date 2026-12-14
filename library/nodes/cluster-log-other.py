import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'jayaprakash-2026-04-29_15:21:37-rados-wip-jaya-bs-testing-tentacle-29-04-2026-distro-default-trial/185866': 'cluster-log/other/cephadm-pull-manifest-unknown',
    'skanta-2026-04-06_14:05:55-rados-wip-bharath14-testing-2026-04-06-1412-squid-distro-default-trial/133531': 'cluster-log/other/cephadm-pull-manifest-unknown',
    'skanta-2026-03-07_15:39:05-rados-wip-bharath4-testing-2026-03-05-1456-tentacle-distro-default-trial/93028': 'cluster-log/other/cephadm-pull-manifest-not-found',
    'skanta-2026-04-14_02:25:39-rados-wip-bharath1-testing-2026-04-14-0415-tentacle-distro-default-trial/150235': 'cluster-log/other/cephadm-pull-copy-from-source',
}


@node('cluster-log/other', 'What did the cluster log report?')
def cluster_log_other(ctx):
    if 'No such file or directory' in ctx.job.reason:
        # podman format: "reading manifest <tag> in <repo>: manifest unknown"
        # or quay format: "reading manifest <tag> in <repo>: unknown: Tag <tag> was deleted or has expired"
        manifest = ctx.search('teuthology.log',
                              r'reading manifest \S+ in \S+: (manifest unknown|unknown: Tag \S+ was deleted)',
                              'reading manifest', 'quay.ceph.io/ceph-ci/ceph', max_hits=1)
        if manifest:
            pull = ctx.search('teuthology.log',
                              r"Command failed on \S+ with status 1: 'sudo \S+/cephadm --image \S+ pull'",
                              'cephadm', 'pull', max_hits=1)
            evidence = [manifest[0]]
            if pull:
                evidence.append(pull[0])
            return done('cephadm-pull-manifest-unknown',
                        f'cephadm could not pull the container image: manifest unknown{at(manifest[0])}; '
                        'because no cluster was deployed, the teardown cluster log check failed with "No such file or directory" (tracker 76028)',
                        *evidence,
                        key='cephadm pull: reading manifest in quay.ceph.io/ceph-ci/ceph: manifest unknown')
        # docker format: "manifest for <repo>:<tag> not found: manifest unknown"
        manifest2 = ctx.search('teuthology.log',
                               r'manifest for \S+ not found: manifest unknown',
                               'manifest unknown', max_hits=1)
        if manifest2:
            pull = ctx.search('teuthology.log',
                              r"Command failed on \S+ with status 1: 'sudo \S+/cephadm --image \S+ pull'",
                              'cephadm', 'pull', max_hits=1)
            evidence = [manifest2[0]]
            if pull:
                evidence.append(pull[0])
            return done('cephadm-pull-manifest-not-found',
                        f'cephadm could not pull the container image: manifest not found{at(manifest2[0])}; '
                        'because no cluster was deployed, the teardown cluster log check failed with "No such file or directory" (tracker 73921)',
                        *evidence,
                        key='cephadm pull: manifest for quay.ceph.io/ceph-ci/ceph not found: manifest unknown')
        # podman copy from source format: "Error: unable to copy from source docker://...: ... no such host"
        copy_failed = ctx.search('teuthology.log',
                                 r'Error: unable to copy from source docker://\S+:.*',
                                 'unable to copy from source docker', max_hits=1)
        if copy_failed:
            cmd = ctx.search('teuthology.log',
                             r"Command failed on \S+ with status 1: 'sudo \S+/cephadm --image \S+.*",
                             'cephadm', max_hits=1)
            evidence = [copy_failed[0]]
            if cmd:
                evidence.append(cmd[0])
            return done('cephadm-pull-copy-from-source',
                        f'cephadm could not pull the container image: unable to copy from source docker{at(copy_failed[0])}; '
                        'because no cluster was deployed, the teardown cluster log check failed with "No such file or directory" (tracker 76020)',
                        *evidence,
                        key='cephadm pull: unable to copy from source docker')
    return unknown('none of the failures this node knows')
# learned: 2026-11-12 bob-analyst, from skanta-2026-04-14_02:25:39-rados-wip-bharath1-testing-2026-04-14-0415-tentacle-distro-default-trial/150235, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
