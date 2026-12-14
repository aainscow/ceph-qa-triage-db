import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'skanta-2026-11-26_03:45:45-rados-wip-bharath21-testing-20261126.005219-main-distro-default-trial/793453': 'cluster-log/message/fastec-read-enoent/redundant-read-after-delete',
}


@node('cluster-log/message/fastec-read-enoent', 'Why did the EC sub-read find the object missing?')
def cluster_log_message_fastec_read_enoent(ctx):
    reporter = ctx.facts.get('reporter', '')
    named = re.search(r'Error -2 reading object (\S+)', ctx.facts.get('message', ''))
    if not reporter.startswith('osd.') or not named:
        return unknown('the tree did not name the OSD and the object')
    obj = named.group(1)
    log = f'remote/*/log/ceph-{reporter}.log.gz'
    sync = ctx.search(log, r'EC sync read for ' + re.escape(obj) + r' result=0',
                      'EC sync read for', max_hits=1)
    delete = ctx.search(log, r'do_osd_op ' + re.escape(obj) + r' \[delete\]',
                        '[delete]', max_hits=1)
    failed = ctx.search(log, r'handle_sub_read: Error -2 reading ' + re.escape(obj) + r'(?!,)',
                        'handle_sub_read: Error -2 reading', max_hits=1)
    if not (sync and delete and failed):
        return unknown(f"{reporter}'s log does not show a finished sync read, then a delete, then the failed sub-read")
    if not sync[0].line < delete[0].line < failed[0].line:
        return unknown(f"in {reporter}'s log the sync read, the delete and the failed sub-read are not in that order")
    return done('redundant-read-after-delete',
                f'{reporter} logged Error -2 reading {obj}{at(failed[0])}: the CLS call'
                f"s sync read had already completed{at(sync[0])} from the first shard to answer "
                f'(the sync read asks every shard, redundant reads), and the call then deleted the '
                f'object{at(delete[0])}; the redundant sub-read to the primary\'s own shard ran '
                'after the delete, found the object gone, and handle_sub_read logged the ENOENT '
                'as [ERR] because it only treats it as harmless on pools with fast_read set. '
                'The read result was not needed and no data was lost: an OSD logging bug that '
                "the test's log-ignorelist does not cover",
                failed[0], sync[0], delete[0],
                key='EC redundant sub-read after the CLS call deleted the object logs [ERR] ENOENT on a pool without fast_read')
# learned: 2026-12-09 Bob, from skanta-2026-11-26_03:45:45-rados-wip-bharath21-testing-20261126.005219-main-distro-default-trial/793453, as qa_triage (bob+files) said
