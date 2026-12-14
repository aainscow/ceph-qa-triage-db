import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'lflores-2026-11-10_03:03:20-rados-wip-lflores-testing-3-2026-11-09-2115-distro-default-gibba/738582': 'crash/abort/specific/cls-2pc-queue-concurrent-op-order/ec-optimized-out-of-order-op',
}

# The op order check's message, on an EC shard pg (pg[4.1s0(...).
BAD_ORDER = (r'(osd\.\d+) pg_epoch: \d+ pg\[(\d+\.[0-9a-f]+)s\d+\(.*\] bad op order, '
             r'already applied (\d+) > this (\d+)')


@node('crash/abort/specific/cls-2pc-queue-concurrent-op-order', 'Why did the ops reach the OSD out of order?')
def crash_abort_specific_cls_2pc_queue_concurrent_op_order(ctx):
    bad = ctx.search('teuthology.log', BAD_ORDER, 'bad op order')
    if not bad:
        return unknown('the op order check did not fail on an EC shard pg')
    found = re.search(BAD_ORDER, bad[0].text)
    osd, pg, applied, this = found.groups()
    log = f'remote/*/log/ceph-{osd}.log.gz'
    pg_re = r'pg\[' + re.escape(pg) + r's\d+\(.*'
    spawned = ctx.search(log, pg_re + r'do_op: spawning a coroutine for EC optimized CALL op',
                         'spawning a coroutine for EC optimized')
    parked = ctx.search(log, pg_re + r'do_op: coroutine op in flight, queuing',
                        'coroutine op in flight, queuing')
    if not spawned or not parked:
        return unknown('the OSD log does not show ops parked behind a Fast EC coroutine')
    test = ctx.facts.get('test', 'the test')
    return done('ec-optimized-out-of-order-op',
                f'{osd} aborted on ceph_abort_msg("out of order op") in PrimaryLogPG::execute_ctx'
                f'{at(bad[0])}: on Fast EC pg {pg}, class-call ops run in a coroutine and the ops '
                f'that arrived meanwhile were parked on waiting_for_coro_op; an older op was '
                f'requeued behind newer ones, so op {this} was applied after {applied}. The '
                f'concurrency of {test} only exposes this OSD requeue-ordering bug',
                bad[0], spawned[0], parked[0],
                key='osd PrimaryLogPG.cc ceph_abort_msg("out of order op") on an EC pg '
                    'with allow_ec_optimizations',
                pg=pg)
# learned: 2026-11-10 Bob, from lflores-2026-11-10_03:03:20-rados-wip-lflores-testing-3-2026-11-09-2115-distro-default-gibba/738582, as qa_triage (bob+files) said
