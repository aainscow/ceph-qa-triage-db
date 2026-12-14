import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at, failure, short

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'skanta-2026-04-30_03:32:50-rados-wip-bharath4-testing-2026-04-29-1417-tentacle-distro-default-trial/186841': 'crash/client/unexplained/dispatch-delay-op-timeout',
    'skanta-2026-10-17_23:46:38-rados-wip-bharath17-testing-20261016.230103-main-distro-default-trial/650895': 'crash/client/unexplained/gtest-failure-did-bind',
    'skanta-2026-10-03_10:12:06-rados-wip-bharath19-testing-20261002.123021-main-distro-default-trial/604392': 'crash/client/unexplained/dispatch-delay-op-timeout',
    'mattywilliams-2026-09-16_14:35:09-rbd-main-distro-default-trial/560984': 'crash/client/unexplained/ec-optimized-out-of-order-op',
    'pdonnell-2026-08-27_01:45:31-rados-wip-pdonnell-testing-20260826.223123-squid-distro-default-trial/518763': 'crash/client/unexplained/old-client-aes256k-keyring',
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844691': 'crash/client/unexplained/crimson-pipeline-wrong-core',
    # Crimson osd.0 aborted on the pipeline's wrong-core assert at 06:31:41 and the watchdog
    # reported it failed at 06:31:53 (then osd.3 and osd.9); the watchdog barked at 06:36:53
    # and the ceph task's wait_for_clean then timed out on ceph status and ceph pg dump.
    # teuthology ran out of disk reading the cores, so none names ceph-osd (tracker 74203).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845030': 'crash/client/unexplained/crimson-pipeline-wrong-core',
    # Crimson osd.14 faulted with SIGSEGV at 09:40:38,681 in
    # crimson::mon::Connection::do_auth_single < renew_rotating_keyring <
    # Client::on_session_opened, while mon.c, out of its zone in stretch mode, kept dropping
    # its session: the hunt closed the authenticated connection to mon.c and opened a new one
    # to the same address, and 'found mon.c' then renewed the keys on the new one. The
    # watchdog reported osd.14 failed at 09:40:46 and barked at 09:45:48 (tracker 84453).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844948': 'crash/client/unexplained/crimson-mon-client-auth-segv',
    # Crimson osd.2, osd.13 and osd.10 aborted at 07:36:37 on interval_map.h's
    # ceph_assert(len == s.length(v)) in ECCommon::ReadPipeline::complete_read_op, as EC client
    # reads that crimson's ECBackend::_read had rounded up to whole stripes wanted 4 to 12 KiB
    # more of each shard than the objects hold (tracker 84449). The watchdog reported them dead
    # at 07:36:46 and barked at osd.10 at 07:41:48; teuthology could not name the cores.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845149': 'crash/client/unexplained/crimson-ec-read-past-object-end',
    # 32 s after the zone thrasher killed zone2 (osd.8-15) at 07:02:04, crimson osd.7, 4 and 6
    # of zone1 aborted at 07:02:36,088-,097 on mini_flat_map's range_check, each just after its
    # ECBackend::handle_rep_read_reply took its own reply from absolute shard 3 (osd.7: PG
    # 3.bs3, acting [NONE,NONE,NONE,7,0,4], from=7(3)). The watchdog reported them at 07:02:44
    # and barked at osd.7 at 07:07:45; teuthology ran out of disk reading the cores, so none
    # names ceph-osd (tracker 84448).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845079': 'crash/client/unexplained/crimson-ec-read-reply-range-check',
}

# An OSD's abort on "out of order op", with or without a cluster name before the
# daemon (tasks.ceph.cluster1.osd.1...), which the crash node does not read as a
# daemon's output.
OUT_OF_ORDER = (r'tasks\.ceph\.(?:([\w-]+)\.)?(osd\.\d+)\.[\w-]+\.stderr:.*/src/osd/'
                r'PrimaryLogPG\.cc: \d+: ceph_abort_msg\("out of order op"\)')
# The op order check's message, on an EC shard pg (pg[2.7s0(...).
BAD_ORDER = (r'(osd\.\d+) pg_epoch: \d+ pg\[(\d+\.[0-9a-f]+)s\d+\(.*\] bad op order, '
             r'already applied (\d+) > this (\d+)')
EC_OPTIMIZATIONS = r'allow_ec_optimizations( to)? true|flag[ _]ec[ _]optimizations:? true'
# A test of an old release's build failing in its own check, and the connect error.
OLD_TEST_FAILURE = r'/ceph-(\d+\.\d+\.\d+)/src/test/cls_rbd/test_cls_rbd\.cc:(\d+): Failure'
CONNECT_EIO = r'cluster\.connect failed with error -5\b'
AES256K = r'auth_preferred_cipher\W+(name\W+)?aes256k'

# The daemon watchdog's report of a daemon that died by itself, with how long since it
# first saw it so (~0s the first time), and its bark, after which it kills every daemon,
# the monitors too: each ceph CLI call the task makes after that can only time out.
WATCHDOG_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~(\d+)s'
OSD_NAME = r'^([\w-]+)\.osd\.(\d+)$'
BARK = r'daemon_watchdog:BARK! unmounting mounts and killing all daemons'
# When teuthology logged a line.
LOGGED_AT = r'^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)'
# The host a command ran on, as teuthology logs the command.
RUN_ON = r'teuthology\.orchestra\.run\.([\w.-]+):> '
# A crimson OSD's abort on its pipeline stage's core (tracker 74203), as only its own log
# has it: the function's line, with the op and the stage it entered; the assert's
# expression, on it or on one of the next lines; and the crash handler's 'Aborting Got
# SIGABRT', with its time.
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
ASSERTION = "Assertion `stage.core == seastar::this_shard_id()' failed"
PIPELINE_OP = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'
PIPELINE_ABORTED = (r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \[shard \d+:\w+\] osd - '
                    r'Aborting Got SIGABRT on shard \d+')
# When a crimson OSD logged a line.
OSD_TIME = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard \d+:'

# A crimson OSD's fault, as only its own log has it, with its time and shard: "ERROR
# 2026-12-12 09:40:38,681 [shard 0:main] osd - Aborting Got SIGSEGV on shard 0 - Stopping
# all shards".
OSD_SEGV = (r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard (\d+):\w+\] osd - '
            r'(?:Aborting )?Got SIGSEGV on shard \d+')
# A frame of its backtrace in the crimson mon client, with its number, the function and its
# bare method: "  0# crimson::mon::Connection::do_auth_single(crimson::mon::Connection::
# request_t) in ceph-osd", or "crimson::mon::Connection::handle_auth_reply_more[abi:cxx11](".
MON_FRAME = r'^\s*(\d+)# (crimson::mon::\w+::(\w+))(?:\[abi:\w+\])?\('
# At most how many lines after the fault its backtrace starts.
FRAMES_AFTER = 60
# The mon client's hunt for a monitor, restarted ("operator() continuing the hunt" from its
# tick, "reopen_session to mon.-1" after a reset) and won ("found mon.c").
HUNT = r'\[shard \d+:\w+\] monc - (?:operator\(\) continuing the hunt|reopen_session to mon\.-1)'
FOUND_MON = r'\[shard \d+:\w+\] monc - found (mon\.\w+)'
# How many lines before the fault are read for the hunt.
HUNT_BEFORE = 400

# A crimson OSD's abort on an EC client read that wanted more of its shards than they hold
# (tracker 84449), as only its own log has it: interval_map's insert assert, hit as ECCommon's
# read pipeline completes the read, just after its 'finish_single_request completing' line.
INTERVAL_LITERAL = 'ceph_assert(len == s.length(v))'
INTERVAL_ASSERT = (r"interval_map\.h:\d+ : In function '[^']*interval_map<[^']*>::insert\("
                   r".*', ceph_assert\(len == s\.length\(v\)\)")
READ_COMPLETING = r'finish_single_request completing hoid=(\S+) res=read_result_t\(r=0\b'
# What the read holds of each shard (buffers_read's maps: '0:{524288~634880(634880)},...'),
# and what it wants of each and pads with zeros ('0:[524288~638976],...').
SHARDS_READ = r'buffers_read=shard_extent_map: \(.*?maps=\{(.*?)\}\), processed_read_requests='
SHARDS_WANTED = r'shard_want_to_read=\{(.*?)\}, zeros_for_decode=\{(.*?)\}'
READ_EXTENTS = r'(\d+):\{([^}]*)\}'
WANT_EXTENTS = r'(\d+):\[([^\]]*)\]'
EXTENT = r'(\d+)~(\d+)'
# The PG a crimson OSD's line is about, as in 'pg[3.3s0('.
PG_OF = r'\bpg\[(\w+\.\w+)\('
# When a crimson OSD logged a line, to the millisecond.
OSD_STAMP = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),(\d+) '
# A crimson OSD's crash handler, on a fatal signal: its first line says when the OSD died,
# whatever killed it.
OSD_CRASHED = (r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),(\d+) (?:\[shard \d+:\w+\] )?osd - '
               r'(?:Aborting )?Got SIG(?:ABRT|SEGV|BUS|FPE|ILL) on shard')
# The frames of the backtrace the crash handler logs after the assert.
READ_FRAME = (r'^\s*\d+# (ECCommon::ReadPipeline::complete_read_op|'
              r'crimson::osd::ECBackend::handle_rep_read_reply)\(')
# At most how many lines before the assert its read's completion is, after it the crash
# handler's line is, and after it the backtrace's frames are.
COMPLETION_BEFORE, ABORT_AFTER, READ_FRAMES_AFTER = 8, 8, 300

# A crimson EC primary's abort on a sub-read reply from a shard of its pool's second zone
# (tracker 84448), as only its own log has it. A pool over two zones (num_zones=2) has
# 2*(k+m) shards, and crimson's ECBackend::handle_rep_read_reply files a reply under its
# absolute shard, k+m or more for the second zone, where the ECCommon read pipeline's
# shard_extent_map_t keys its mini_flat_map by relative shard (0..k+m-1). The reply's line,
# "DEBUG 2026-12-12 07:02:36,088 [shard 2:main] osd -  pg_epoch 64 pg[3.bs3( ... sis=63)
# [NONE,NONE,NONE,7,0,4]p7(3) r=3 ... ECBackend::handle_rep_read_reply: from=7(3)
# reply=ECSubReadReply(...", comes a few lines before, on the same reactor, "ERROR 2026-12-12
# 07:02:36,088 [shard 2:main] osd - /ceph/rpmbuild/BUILD/ceph/src/common/mini_flat_map.h:46 :
# In function 'void mini_flat_map<KeyT, ValueT, IntT>::range_check(KeyT) const [with KeyT =
# shard_id_t; ...]', ceph_assert(0 <= i_s && i_u < max_size())", then "Aborting Got SIGABRT
# on shard 2". The backtrace, where the OSD logs it (up to some 1700 lines later, once its
# other reactors stop), has " 6# ECUtil::shard_extent_map_t::insert_in_shard(...)" and
# " 7# crimson::osd::ECBackend::handle_rep_read_reply(ECSubReadReply&)".
RANGE_LITERAL = 'range_check(KeyT)'
RANGE_CHECK = (r"mini_flat_map\.h:\d+ : In function '[^']*range_check\(KeyT\) const "
               r"\[with KeyT = shard_id_t;.*ceph_assert\(0 <= i_s && i_u < max_size\(\)\)")
RANGE_ASSERTION = 'ceph_assert(0 <= i_s && i_u < max_size())'
# The reply being filed: the reactor, and the OSD and absolute shard it is from; the PG and
# its acting set, from the same line.
READ_REPLY = r'\[shard (\d+):\w+\] osd - .*ECBackend::handle_rep_read_reply: from=(\d+)\((\d+)\)'
REPLY_PG = r'pg\[(\w+\.\w+)\(.*?\) (\[[\w,]*\])p\d+\(\d+\)'
OSD_SHARD = r'\[shard (\d+):\w+\] osd - '
RANGE_FRAME = (r'^\s*\d+# (ECUtil::shard_extent_map_t::insert_in_shard|'
               r'crimson::osd::ECBackend::handle_rep_read_reply)\(')
# At most how many lines before the assert the reply is, after it the crash handler's line
# is, and after it the backtrace's frames are.
REPLY_BEFORE, RANGE_ABORT_AFTER, RANGE_FRAMES_AFTER = 20, 20, 3000


def ec_out_of_order_op(ctx):
    """done if an OSD aborted on "out of order op" on an EC pg with Fast EC on,
    before the client failed; None otherwise."""
    aborted = ctx.search('teuthology.log', OUT_OF_ORDER, 'ceph_abort_msg("out of order op")')
    if not aborted:
        return None
    fail = failure(ctx)
    if fail and aborted[0].line > fail.line:
        return None
    bad = ctx.search('teuthology.log', BAD_ORDER, 'bad op order')
    optimized = ctx.search('teuthology.log', EC_OPTIMIZATIONS, 'ec_optimizations',
                           'ec optimizations', max_hits=1)
    if not bad or not optimized:
        return None
    who = re.search(OUT_OF_ORDER, aborted[0].text)
    order = re.search(BAD_ORDER, bad[0].text)
    cluster, osd = who.group(1) or 'ceph', who.group(2)
    pg, applied, this = order.group(2), order.group(3), order.group(4)
    program = ctx.facts.get('program', 'the client')
    return done('ec-optimized-out-of-order-op',
                f'{osd} of {cluster} aborted on ceph_abort_msg("out of order op") in '
                f'PrimaryLogPG::execute_ctx{at(aborted[0])}: on EC pg {pg}, with '
                f'allow_ec_optimizations, op {this} reached it after {applied} was applied, '
                'reordered while ops waited behind a Fast EC class-call coroutine; with its '
                f'OSDs down, {program} then failed', bad[0], aborted[0], optimized[0],
                key='osd PrimaryLogPG.cc ceph_abort_msg("out of order op") on an EC pg '
                    'with allow_ec_optimizations',
                daemon=osd, cluster=cluster, source='osd/PrimaryLogPG.cc',
                message='ceph_abort_msg("out of order op")', pg=pg)


def old_client_aes256k_keyring(ctx):
    """done if ceph_test_cls_rbd, built from an old release, failed to connect with
    -EIO in its set-up on a cluster whose cipher is aes256k; None otherwise."""
    failed = ctx.search('teuthology.log', OLD_TEST_FAILURE, 'test_cls_rbd.cc')
    if not failed:
        return None
    connect = ctx.search('teuthology.log', CONNECT_EIO, 'cluster.connect failed with error -5')
    if not connect or connect[0].line < failed[0].line:
        return None
    cipher = ctx.search('teuthology.log', AES256K, 'auth_preferred_cipher', max_hits=1)
    if not cipher:
        return None
    found = re.search(OLD_TEST_FAILURE, failed[0].text)
    version, line = found.group(1), found.group(2)
    return done('old-client-aes256k-keyring',
                f'the ceph_test_cls_rbd of release {version} failed at test_cls_rbd.cc:{line}'
                f'{at(connect[0])} with "cluster.connect failed with error -5" (-EIO): the '
                'cluster uses the aes256k cipher, so the keyring the client reads holds a key '
                'type the old client cannot decode, and librados connect() returned the '
                'keyring load error before any I/O; the test binary then failed',
                failed[0], connect[0], cipher[0],
                key='ceph_test_cls_rbd of an old release: cluster.connect failed with error -5 '
                    'on an aes256k cluster',
                program='ceph_test_cls_rbd', error='-5', cipher='aes256k')


def crimson_pipeline_wrong_core(ctx):
    """done if the OSD the daemon watchdog barked about aborted, in its own log, on the
    crimson pipeline's stage.core == this_shard_id() assert in enter_maybe_sync for
    ConnectionPipeline::AwaitActive; None otherwise. A crimson OSD writes its crash only
    to its own log, so teuthology.log has only the bark and the core files, which may
    name no program; the tree then takes the crash for a client's."""
    # The daemon watchdog's bark at an OSD, as the failure reason gives it.
    barked = re.search(r'WatchDog barked due to Daemon ([\w-]+)\.osd\.(\d+) has failed',
                       ctx.job.reason)
    if not barked:
        return None
    cluster, osd = barked.group(1), barked.group(2)
    # The abort, as only the OSD's own log has it: the function's line, with the op and
    # the stage it entered, and the assert's expression, on the same line or, where other
    # shards' writes split the message, on one of the next; then the abort itself.
    function_line = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
    assert_line = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
    op_of = r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)'
    abort_line = r'(\d\d:\d\d:\d\d),\d+ \[shard \d+:\w+\] osd - Aborting Got SIGABRT on shard \d+'
    for log in (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
                f'remote/*/log/*/{cluster}-osd.{osd}.log.gz'):
        function = ctx.search(log, function_line, 'PipelineHandle::enter_maybe_sync(',
                              max_hits=1)
        if not function:
            continue
        asserted = ctx.search(log, assert_line, 'stage.core == seastar::this_shard_id()',
                              max_hits=1)
        if not asserted or asserted[0].file != function[0].file or \
                not 0 <= asserted[0].line - function[0].line <= 3:
            return None
        if 'AwaitActive' not in function[0].text + asserted[0].text:
            return None
        op = re.search(op_of, function[0].text)
        what = f'a {op.group(1)}' if op else 'an op'
        aborted = [h for h in ctx.search(log, abort_line, 'Aborting Got SIGABRT', max_hits=1)
                   if h.file == asserted[0].file and 0 <= h.line - asserted[0].line <= 60]
        time = re.search(abort_line, aborted[0].text).group(1) if aborted else ''
        fail = failure(ctx)
        dumped = ctx.first('coredump')
        lines = [function[0]]
        if asserted[0].line != function[0].line:
            lines.append(asserted[0])
        lines += aborted
        lines += [h for h in (fail, dumped) if h]
        return done('crimson-pipeline-wrong-core',
                    f'osd.{osd}, the OSD the watchdog barked about, aborted'
                    + (f' at {time}' if time else '') +
                    ' on "Assertion `stage.core == seastar::this_shard_id()\' failed" in '
                    f'crimson::PipelineHandle::enter_maybe_sync, in its own log: {what} '
                    'entered ConnectionPipeline::AwaitActive on another shard than the '
                    'stage\'s. A crimson OSD writes its crash only to its own log, so '
                    'teuthology.log shows only the bark and the core files; the dead OSD, '
                    'not a client, is what failed the job',
                    *lines,
                    key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
                    daemon=f'osd.{osd}', daemon_type='osd', cluster=cluster,
                    assert_function='PipelineHandle::enter_maybe_sync',
                    assertion='stage.core == seastar::this_shard_id()',
                    source='crimson/common/operation.h',
                    stage='ConnectionPipeline::AwaitActive', log=asserted[0].file,
                    **({'op': op.group(1)} if op else {}))
    return None


def first_dead_osds(ctx):
    """[(cluster, osd, line)]: the OSDs of the daemon watchdog's first report of daemons
    that died by themselves (its '~0s' lines before its first later one); at most 3."""
    found = []
    for hit in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=8):
        seen = re.search(WATCHDOG_FAILED, hit.text)
        if seen.group(2) != '0':
            break
        who = re.match(OSD_NAME, seen.group(1))
        if who:
            found.append((who.group(1), who.group(2), hit))
    return found[:3]


def osd_logs(ctx, cluster, osd):
    """The archive's paths of an OSD's own log: under the host the ceph task started it on
    (its start command in teuthology.log), or, if teuthology.log does not show it, under
    any host."""
    path = f'/var/log/ceph/{cluster}-osd.{osd}.log'
    started = ctx.search('teuthology.log',
                         RUN_ON + r'.*daemon-helper \w+ .*ceph-osd .*-i ' + osd + r' 2>> '
                         + re.escape(path) + '$',
                         path, max_hits=1)
    if started:
        host = re.search(RUN_ON, started[0].text).group(1)
        return (f'remote/{host}/log/{cluster}-osd.{osd}.log.gz',)
    return (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
            f'remote/*/log/*/{cluster}-osd.{osd}.log.gz')


def crimson_wrong_core_first_dead(ctx):
    """done if, in a crimson job whose failure reason does not name the daemon watchdog's
    bark (a ceph CLI call that timed out after the bark killed the monitors, say), an OSD
    of the watchdog's first report of daemons that died by themselves, made before the bark,
    which came before the job failed, had aborted in its own log, no later than that report,
    on the pipeline's stage.core == this_shard_id() assert in PipelineHandle::enter_maybe_sync
    at ConnectionPipeline::AwaitActive; None otherwise, such as when the OSD aborted only
    after the job had failed."""
    reason = ctx.job.reason or ''
    if 'crimson' not in (ctx.job.description or '') or 'WatchDog barked' in reason:
        return None
    fail = failure(ctx)
    barked = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    if not fail or not barked or not barked[0].line < fail.line:
        return None
    for cluster, osd, reported in first_dead_osds(ctx):
        stamp = re.match(LOGGED_AT, reported.text)
        if not stamp or not reported.line < barked[0].line:
            continue
        reported_at = f'{stamp.group(1)} {stamp.group(2)}'
        for log in osd_logs(ctx, cluster, osd):
            function = ctx.search(log, PIPELINE_FUNCTION, 'PipelineHandle::enter_maybe_sync(',
                                  max_hits=1)
            if not function:
                continue
            crashed = function[0]
            near = list(ctx.between(max(1, crashed.line - 20), crashed.line + 3, crashed.file))
            following = [h for h in near if crashed.line <= h.line <= crashed.line + 3]
            asserted = [h for h in following if re.search(PIPELINE_ASSERT, h.text)]
            aborted = [h for h in following
                       if h.line > crashed.line and re.search(PIPELINE_ABORTED, h.text)]
            if not asserted and not aborted:
                break
            if 'AwaitActive' not in crashed.text + ''.join(h.text for h in asserted[:1]):
                break
            # When it aborted: the crash handler's line just after the assert, or else the
            # last line before the assert that says when it was logged.
            timed = [h for h in near if h.line < crashed.line and re.search(OSD_TIME, h.text)]
            shown = aborted[0] if aborted else (timed[-1] if timed else None)
            logged_at = re.search(OSD_TIME, shown.text) if shown else None
            if not logged_at:
                break
            died_at = f'{logged_at.group(1)} {logged_at.group(2)}'
            if not died_at <= reported_at:
                break
            op = re.search(PIPELINE_OP, crashed.text)
            what = f'a {op.group(1)}' if op else 'an op'
            stage = op.group(2) if op else 'ConnectionPipeline::AwaitActive'
            program = ctx.facts.get('program', 'the client')
            dumped = ctx.first('coredump')
            lines = [crashed]
            if asserted and asserted[0].line != crashed.line:
                lines.append(asserted[0])
            lines += aborted[:1] + [reported, barked[0], fail]
            if dumped:
                lines.append(dumped)
            facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                     'assert_function': 'PipelineHandle::enter_maybe_sync',
                     'assertion': 'stage.core == seastar::this_shard_id()',
                     'source': 'crimson/common/operation.h', 'stage': stage,
                     'log': crashed.file}
            if op:
                facts['op'] = op.group(1)
            return done(
                'crimson-pipeline-wrong-core',
                f'osd.{osd}, a crimson OSD, aborted in its own log at {died_at[11:]} on '
                f'"{ASSERTION}" in crimson::PipelineHandle::enter_maybe_sync '
                f'(src/crimson/common/operation.h): {what} entered {stage} on another shard '
                f"than the stage's (tracker 74203). The daemon watchdog reported osd.{osd} "
                f'failed{at(reported)}, barked{at(barked[0])} and killed every daemon, the '
                f'monitors too, so the {program} command the job ran next got no answer and '
                'failed. teuthology.log does not show the crash, because a crimson OSD writes '
                'it only to its own log, and no core line names the OSD, so the tree took the '
                "cores for a client's: the dead OSD is what failed the job",
                *lines,
                key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
                **facts,
            )
    return None


def crimson_mon_client_auth_segv(ctx):
    """done if, in a crimson job, the OSD the daemon watchdog barked about faulted with
    SIGSEGV in its own log, no later than the watchdog's last report of it before the bark,
    and its backtrace starts (frame 0 to 2) in the crimson mon client's auth handshake
    (crimson::mon::Connection::do_auth_single, handle_auth_reply_more, handle_auth_done):
    tracker 84453. None otherwise."""
    if 'crimson' not in (ctx.job.description or ''):
        return None
    barked = re.search(r'WatchDog barked due to Daemon ([\w-]+)\.osd\.(\d+) has failed',
                       ctx.job.reason or '')
    if not barked:
        return None
    cluster, osd = barked.group(1), barked.group(2)
    bark = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    if not bark:
        return None
    # The watchdog's last report of the OSD as newly failed before the bark: earlier ones
    # may be of the thrasher stopping it, which the watchdog reports too, then restored.
    reports = [h for h in ctx.search('teuthology.log',
                                     r'daemon_watchdog:daemon ' + re.escape(cluster)
                                     + r'\.osd\.' + osd + r' is failed for ~0s',
                                     f'daemon {cluster}.osd.{osd} is failed for ~0s',
                                     max_hits=200)
               if h.line < bark[0].line]
    if not reports:
        return None
    report = reports[-1]
    stamp = re.match(LOGGED_AT, report.text)
    if not stamp:
        return None
    reported_at = f'{stamp.group(1)} {stamp.group(2)}'
    for log in osd_logs(ctx, cluster, osd):
        faulted = ctx.search(log, OSD_SEGV, 'Got SIGSEGV on shard', max_hits=1)
        if not faulted:
            continue
        fault = faulted[0]
        segv = re.search(OSD_SEGV, fault.text)
        faulted_at = f'{segv.group(1)} {segv.group(2)}'
        if not faulted_at <= reported_at:
            return None
        # The crimson mon client's frames of the backtrace that follows the fault, in order,
        # up to where a second copy of it starts again at frame 0.
        stack = []
        number = -1
        for hit in ctx.search(fault.file, MON_FRAME, '# crimson::mon::', max_hits=40):
            if not 0 < hit.line - fault.line <= FRAMES_AFTER:
                continue
            frame = re.search(MON_FRAME, hit.text)
            if int(frame.group(1)) <= number:
                break
            number = int(frame.group(1))
            stack.append((frame.group(2), frame.group(3), int(frame.group(1)), hit))
        if not stack:
            return None
        function, method, first_number, first = stack[0]
        if first_number > 2 or 'auth' not in method.lower():
            return None
        names = []
        for entry in stack:
            if entry[0] not in names:
                names.append(entry[0])
        caller = next((n for n in names if n != function), '')
        caller_hit = next((entry[3] for entry in stack if entry[0] == caller), None)
        # The hunt just before the fault: its last restart, and the mon it then found.
        window = [h for h in ctx.between(max(1, fault.line - HUNT_BEFORE), fault.line, fault.file)
                  if h.line < fault.line]
        hunted = [h for h in window if re.search(HUNT, h.text)]
        won = [h for h in window if re.search(FOUND_MON, h.text)]
        lines = []
        sentence = (f'osd.{osd}, the OSD the daemon watchdog barked about, faulted with SIGSEGV '
                    f'in its own log at {faulted_at[11:]}, in {function}'
                    + (f', called from {caller}' if caller else '')
                    + ': its mon client crashed in its auth handshake with a monitor')
        if hunted and won and hunted[-1].line < won[-1].line:
            mon = re.search(FOUND_MON, won[-1].text).group(1)
            lines += [hunted[-1], won[-1]]
            sentence += (f'. Just before, its hunt for a monitor had restarted and then found '
                         f'{mon}: the crimson mon client looks its pending mon connections up '
                         "by the monitor's address, so an auth step of a connection the restart "
                         'had closed reached the new connection to the same monitor, whose '
                         'auth is not set up yet (tracker 84453)')
        else:
            sentence += ("; the crimson mon client looks its pending mon connections up by the "
                         "monitor's address, so an auth step of a connection a hunt restart "
                         'closed reaches the new, unauthenticated one (tracker 84453)')
        sentence += (f'. The watchdog reported osd.{osd} failed{at(report)} and barked'
                     f'{at(bark[0])}. A crimson OSD writes its crash only to its own log, so '
                     'teuthology.log shows only the bark and the core files; the dead OSD, '
                     'not a client, is what failed the job')
        lines += [fault, first]
        if caller_hit:
            lines.append(caller_hit)
        lines += [report, bark[0]]
        fail = failure(ctx)
        dumped = ctx.first('coredump')
        lines += [h for h in (fail, dumped) if h]
        facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                 'signal': 'SIGSEGV', 'function': function, 'function_name': function,
                 'top': ' < '.join(names[:5]), 'log': fault.file, 'shard': segv.group(3)}
        if caller:
            facts['caller'] = caller
        return done('crimson-mon-client-auth-segv', sentence, *lines,
                    key='crimson OSD SIGSEGV in the mon client auth handshake '
                        '(crimson::mon::Connection)',
                    **facts)
    return None


def first_report(ctx, most=8):
    """[(cluster, osd, line)]: the OSDs of the daemon watchdog's first report of daemons
    that died by themselves (its '~0s' lines before its first later one); at most most."""
    found = []
    for hit in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=16):
        seen = re.search(WATCHDOG_FAILED, hit.text)
        if seen.group(2) != '0':
            break
        who = re.match(OSD_NAME, seen.group(1))
        if who:
            found.append((who.group(1), who.group(2), hit))
    return found[:most]


def extent_ends(pairs):
    """{shard: where its furthest extent ends}, of (shard, extents) pairs such as
    ('0', '524288~634880(634880)')."""
    ends = {}
    for shard, extents in pairs:
        for start, length in re.findall(EXTENT, extents):
            ends[shard] = max(ends.get(shard, 0), int(start) + int(length))
    return ends


def shards_lacking(text):
    """{shard: how many bytes}: how much more of each shard the EC read whose completion
    line is text wanted (shard_want_to_read) than it read of it or padded with zeros; only
    the shards it read or padded count."""
    read = re.search(SHARDS_READ, text)
    wanted = re.search(SHARDS_WANTED, text)
    if not read or not wanted:
        return {}
    held = extent_ends(re.findall(READ_EXTENTS, read.group(1)))
    padded = extent_ends(re.findall(WANT_EXTENTS, wanted.group(2)))
    lacking = {}
    for shard, end in extent_ends(re.findall(WANT_EXTENTS, wanted.group(1))).items():
        if shard not in held and shard not in padded:
            continue
        have = max(held.get(shard, 0), padded.get(shard, 0))
        if end > have:
            lacking[shard] = end - have
    return lacking


def first_death(ctx, log):
    """How a crimson OSD's own log, log, shows it died first, as a dict with its kind and
    when ('order'): 'read-past-end' if it aborted on interval_map's insert assert just as an
    EC read completed that wanted more of its shards than they returned; 'unshown' if it
    aborted on that assert with no such read just before it; 'other' if another crash came
    first. None if the log shows no crash."""
    asserted = ctx.search(log, INTERVAL_ASSERT, INTERVAL_LITERAL, max_hits=1)
    crashed = ctx.search(log, OSD_CRASHED, 'Got SIG', max_hits=1)
    if asserted and crashed and asserted[0].file != crashed[0].file:
        return None
    if crashed and (not asserted or crashed[0].line < asserted[0].line):
        stamp = re.search(OSD_CRASHED, crashed[0].text)
        return {'kind': 'other', 'line': crashed[0],
                'order': (stamp.group(1), stamp.group(2), int(stamp.group(3)))}
    if not asserted:
        return None
    hit = asserted[0]
    stamp = re.search(OSD_STAMP, hit.text)
    if not stamp:
        return None
    order = (stamp.group(1), stamp.group(2), int(stamp.group(3)))
    near = list(ctx.between(max(1, hit.line - COMPLETION_BEFORE), hit.line + ABORT_AFTER,
                            hit.file))
    completing = [h for h in near if h.line < hit.line and re.search(READ_COMPLETING, h.text)]
    lacking = shards_lacking(completing[-1].text) if completing else {}
    if not lacking:
        return {'kind': 'unshown', 'line': hit, 'order': order}
    pg = re.search(PG_OF, completing[-1].text)
    aborted = [h for h in near if h.line > hit.line and re.search(OSD_CRASHED, h.text)]
    frames = [h for h in ctx.search(hit.file, READ_FRAME, 'complete_read_op(',
                                    'handle_rep_read_reply(', max_hits=8)
              if 0 < h.line - hit.line <= READ_FRAMES_AFTER]
    return {'kind': 'read-past-end', 'line': hit, 'order': order,
            'died_at': f'{stamp.group(1)} {stamp.group(2)}', 'completing': completing[-1],
            'aborted': aborted[:1], 'frames': frames, 'lacking': lacking,
            'object': re.search(READ_COMPLETING, completing[-1].text).group(1),
            'pg': pg.group(1) if pg else ''}


def crimson_ec_read_past_end(ctx):
    """done if, in a crimson job, the OSD that died first of those in the daemon watchdog's
    first report of daemons that died by themselves, made before the job failed, had aborted
    in its own log, no later than that report, on interval_map's insert assert
    (ceph_assert(len == s.length(v))) just as an EC client read completed that wanted more of
    its shards than they returned: crimson's ECBackend::_read rounds a read up to whole
    stripes past the object's end (tracker 84449). None otherwise, such as when another OSD
    of the report died first, on another crash."""
    if 'crimson' not in (ctx.job.description or ''):
        return None
    fail = failure(ctx)
    reported = first_report(ctx)
    if not fail or not reported or reported[0][2].line > fail.line:
        return None
    stamp = re.match(LOGGED_AT, reported[0][2].text)
    if not stamp:
        return None
    reported_at = f'{stamp.group(1)} {stamp.group(2)}'
    deaths = []
    for cluster, osd, seen in reported:
        for log in osd_logs(ctx, cluster, osd):
            death = first_death(ctx, log)
            if death:
                deaths.append((death['order'], osd, cluster, seen, death))
                break
    if not deaths:
        return None
    deaths.sort(key=lambda item: item[0])
    ours = [item for item in deaths if item[4]['kind'] == 'read-past-end'
            and item[4]['died_at'] <= reported_at]
    if not ours or ours[0][1] != deaths[0][1]:
        return None
    osd, cluster, seen, death = ours[0][1], ours[0][2], ours[0][3], ours[0][4]
    others = sorted((item[1] for item in ours[1:]), key=int)
    barked = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    bark = barked[0] if barked and barked[0].line <= fail.line else None
    lacking = death['lacking']
    shards = sorted(lacking, key=int)
    most = max(lacking.values())
    names = ['interval_map::insert']
    for frame in death['frames']:
        name = re.search(READ_FRAME, frame.text).group(1)
        if name not in names:
            names.append(name)
    caller = names[1] if len(names) > 1 else ''
    lines = [death['completing'], death['line']] + death['aborted'] + death['frames'][:2]
    lines += [item[4]['line'] for item in ours[1:3]]
    lines.append(seen)
    if bark:
        lines.append(bark)
    lines.append(fail)
    dumped = ctx.first('coredump')
    if dumped:
        lines.append(dumped)
    which = ('shards ' + ' and '.join(shards)) if len(shards) > 1 else f'shard {shards[0]}'
    held = 'they' if len(shards) > 1 else 'it'
    dead = 'OSDs' if others else 'OSD'
    sentence = (
        f'osd.{osd}, a crimson OSD, aborted in its own log at {death["died_at"][11:]} on '
        '"ceph_assert(len == s.length(v))" in interval_map::insert (src/common/interval_map.h)'
        + (f', called from {caller}' if caller else '')
        + f', as it completed an EC client read of {death["object"]}'
        + (f' in PG {death["pg"]}' if death['pg'] else '')
        + f': the read wanted up to {most} bytes more of {which} than {held} returned, past '
        "the end of the object, because crimson's ECBackend::_read rounds a read up to whole "
        "stripes without clipping it at the object's size (tracker 84449)"
        + (f'; osd.{", osd.".join(others)} aborted the same way' if others else '')
        + f'. The daemon watchdog reported the dead {dead}{at(seen)}'
        + (f' and barked{at(bark)}' if bark else '')
        + '. teuthology.log does not show the crashes, as a crimson OSD writes them only to '
        'its own log, and no core line names its program, so the tree took the cores for a '
        f"client's: the dead {dead}, not a client, failed the job")
    facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
             'assert_function': 'interval_map::insert',
             'function_name': 'interval_map::insert', 'assertion': 'len == s.length(v)',
             'source': 'common/interval_map.h', 'log': death['line'].file,
             'object': death['object'], 'short_shards': ' '.join(shards),
             'top': ' < '.join(names),
             'dead_osds': ' '.join('osd.' + item[1]
                                   for item in sorted(ours, key=lambda item: int(item[1])))}
    if death['pg']:
        facts['pg'] = death['pg']
    if caller:
        facts['caller'] = caller
    return done('crimson-ec-read-past-object-end', sentence, *lines,
                key='crimson OSD abort: EC read wanted more of its shards than the object '
                    'holds, interval_map::insert ceph_assert(len == s.length(v))',
                **facts)


def range_check_death(ctx, log):
    """How a crimson OSD's own log, log, shows it died first, as a dict with its kind and
    when ('order'): 'range-check' if it aborted on mini_flat_map::range_check's assert as
    crimson's ECBackend::handle_rep_read_reply filed a sub-read reply from a shard of its
    pool's second zone (the reply's line just before it on the same reactor, from a shard in
    the second half of the PG's acting set, or the handler's frame in its backtrace);
    'unshown' if it aborted on that assert without either, or on a reply from a first-zone
    shard; 'other' if another crash came first. None if the log shows no crash."""
    asserted = ctx.search(log, RANGE_CHECK, RANGE_LITERAL, max_hits=1)
    crashed = ctx.search(log, OSD_CRASHED, 'Got SIG', max_hits=1)
    if asserted and crashed and asserted[0].file != crashed[0].file:
        return None
    if crashed and (not asserted or crashed[0].line < asserted[0].line):
        stamp = re.search(OSD_CRASHED, crashed[0].text)
        return {'kind': 'other', 'line': crashed[0],
                'order': (stamp.group(1), stamp.group(2), int(stamp.group(3)))}
    if not asserted:
        return None
    hit = asserted[0]
    stamp = re.search(OSD_STAMP, hit.text)
    reactor = re.search(OSD_SHARD, hit.text)
    if not stamp or not reactor:
        return None
    order = (stamp.group(1), stamp.group(2), int(stamp.group(3)))
    unshown = {'kind': 'unshown', 'line': hit, 'order': order,
               'died_at': f'{stamp.group(1)} {stamp.group(2)}'}
    near = list(ctx.between(max(1, hit.line - REPLY_BEFORE), hit.line + RANGE_ABORT_AFTER,
                            hit.file))
    replies = []
    for line in near:
        found = re.search(READ_REPLY, line.text) if line.line < hit.line else None
        if found and found.group(1) == reactor.group(1):
            replies.append((line, found))
    frames = [h for h in ctx.search(hit.file, RANGE_FRAME, 'insert_in_shard(',
                                    'handle_rep_read_reply(', max_hits=4)
              if 0 < h.line - hit.line <= RANGE_FRAMES_AFTER]
    called = [h for h in frames if 'handle_rep_read_reply' in h.text]
    if not replies and not called:
        return unshown
    reply, sender, reply_from, pg, acting, down = None, '', '', '', '', 0
    if replies:
        reply, found = replies[-1]
        sender = f'osd.{found.group(2)}, shard {found.group(3)}'
        reply_from = f'{found.group(2)}({found.group(3)})'
        shown = re.search(REPLY_PG, reply.text)
        if shown:
            pg, acting = shown.group(1), shown.group(2)
            members = acting.strip('[]').split(',')
            # A reply from a shard of the first zone fits the read's map: the range check
            # then failed for another reason.
            if int(found.group(3)) < len(members) // 2:
                return unshown
            for member in members:
                if member != 'NONE':
                    break
                down += 1
    aborted = [h for h in near if h.line > hit.line and re.search(OSD_CRASHED, h.text)]
    return {'kind': 'range-check', 'line': hit, 'order': order,
            'died_at': f'{stamp.group(1)} {stamp.group(2)}', 'reply': reply,
            'sender': sender, 'reply_from': reply_from, 'pg': pg, 'acting': acting,
            'down': down, 'aborted': aborted[:1], 'frames': frames[:2]}


def crimson_ec_read_reply_range_check(ctx):
    """done if, in a crimson job, the OSD that died first of those in the daemon watchdog's
    first report of daemons that died by themselves, made before the job failed, had aborted
    in its own log, no later than that report, on mini_flat_map::range_check's
    ceph_assert(0 <= i_s && i_u < max_size()) as crimson's ECBackend::handle_rep_read_reply
    filed a sub-read reply from a shard of its pool's second zone, as range_check_death reads
    it (tracker 84448). None otherwise, such as when another OSD of the report died first, on
    another crash."""
    if 'crimson' not in (ctx.job.description or ''):
        return None
    fail = failure(ctx)
    reported = first_report(ctx)
    if not fail or not reported or reported[0][2].line > fail.line:
        return None
    stamp = re.match(LOGGED_AT, reported[0][2].text)
    if not stamp:
        return None
    reported_at = f'{stamp.group(1)} {stamp.group(2)}'
    deaths = []
    for cluster, osd, seen in reported:
        for log in osd_logs(ctx, cluster, osd):
            death = range_check_death(ctx, log)
            if death:
                deaths.append((death['order'], osd, cluster, seen, death))
                break
    if not deaths:
        return None
    deaths.sort(key=lambda item: item[0])
    ours = [item for item in deaths if item[4]['kind'] == 'range-check'
            and item[4]['died_at'] <= reported_at]
    if not ours or ours[0][1] != deaths[0][1]:
        return None
    osd, cluster, seen, death = ours[0][1], ours[0][2], ours[0][3], ours[0][4]
    others = ['osd.' + item[1] for item in sorted(ours[1:], key=lambda item: int(item[1]))]
    barked = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    bark = barked[0] if barked and barked[0].line <= fail.line else None
    frames = death['frames']
    inserted = any('insert_in_shard' in h.text for h in frames)
    handled = any('handle_rep_read_reply' in h.text for h in frames)
    called = (', called from ECUtil::shard_extent_map_t::insert_in_shard < '
              'crimson::osd::ECBackend::handle_rep_read_reply') if inserted and handled else ''
    took = ''
    if death['reply']:
        took = (", right after its ECBackend::handle_rep_read_reply took a sub-read reply "
                f"from {death['sender']}")
        if death['pg']:
            took += f" for PG {death['pg']} (acting set {death['acting']}"
            took += (f", no OSD for its first {death['down']} shards)" if death['down']
                     else ')')
    if len(others) > 1:
        also = ', '.join(others[:-1]) + ' and ' + others[-1]
    else:
        also = others[0] if others else ''
    dead = 'OSDs' if others else 'OSD'
    sentence = (
        f'osd.{osd}, a crimson OSD, aborted in its own log at {death["died_at"][11:]} on '
        f'"{RANGE_ASSERTION}" in mini_flat_map::range_check (src/common/mini_flat_map.h)'
        + called + took
        + ': in a pool over two zones crimson files a reply under its absolute shard, k+m or '
        "more for the second zone, where the EC read pipeline's per-shard map holds only the "
        'k+m relative shards (tracker 84448)'
        + (f'; {also} aborted the same way' if also else '')
        + f'. The daemon watchdog reported the dead {dead}{at(seen)}'
        + (f' and barked{at(bark)}' if bark else '')
        + '. teuthology.log does not show the crashes, as a crimson OSD writes them only to '
        'its own log, and no core line names its program, so the tree took the cores for a '
        f"client's: the dead {dead}, not a client, failed the job")
    lines = ([death['reply']] if death['reply'] else []) + [death['line']]
    lines += death['aborted'] + frames
    lines += [item[4]['line'] for item in ours[1:3]]
    lines.append(seen)
    if bark:
        lines.append(bark)
    lines.append(fail)
    dumped = ctx.first('coredump')
    if dumped:
        lines.append(dumped)
    facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
             'assert_function': 'mini_flat_map::range_check',
             'function_name': 'mini_flat_map::range_check',
             'assertion': '0 <= i_s && i_u < max_size()',
             'function': 'ECBackend::handle_rep_read_reply',
             'source': 'common/mini_flat_map.h', 'log': death['line'].file,
             'dead_osds': ' '.join('osd.' + item[1]
                                   for item in sorted(ours, key=lambda item: int(item[1])))}
    if called:
        facts['caller'] = 'ECUtil::shard_extent_map_t::insert_in_shard'
        facts['top'] = ('mini_flat_map::range_check < ECUtil::shard_extent_map_t::'
                        'insert_in_shard < crimson::osd::ECBackend::handle_rep_read_reply')
    if death['reply_from']:
        facts['reply_from'] = death['reply_from']
    if death['pg']:
        facts['pg'] = death['pg']
    return done('crimson-ec-read-reply-range-check', sentence, *lines,
                key='crimson OSD abort: mini_flat_map range_check on an EC sub-read reply in '
                    'ECBackend::handle_rep_read_reply',
                **facts)


@node('crash/client/unexplained', 'Why did the program fail?')
def crash_client_unexplained(ctx):
    found = ec_out_of_order_op(ctx)
    if found:
        return found
    if ctx.facts.get('program') == 'ceph_test_cls_rbd':
        found = old_client_aes256k_keyring(ctx)
        if found:
            return found
    if ctx.facts.get('program') == 'ceph_test_msgr':
        failed = ctx.search('teuthology.log', r'src/test/msgr/test_msgr\.cc:(\d+): Failure',
                            'test_msgr.cc:')
        bound = ctx.search('teuthology.log', r'AsyncMessenger\.cc: \d+: FAILED ceph_assert\(!did_bind\)',
                           'did_bind')
        if failed and bound and failed[0].line < bound[0].line:
            line = re.search(r'test_msgr\.cc:(\d+): Failure', failed[0].text).group(1)
            expected = ctx.between(failed[0].line + 1, failed[0].line + 2)
            what = short(re.sub(r'^.*?\.std(err|out):', '', expected[-1].text)) if expected else ''
            runs = ctx.search('teuthology.log', r'\[ RUN      \] (\S+)', '[ RUN      ]',
                              max_hits=200)
            before = [h for h in runs if h.line < failed[0].line]
            test = re.search(r'\[ RUN      \] (\S+)', before[-1].text).group(1) if before else 'a test'
            return done('gtest-failure-did-bind',
                        f'{test} failed its own check at test_msgr.cc:{line}{at(failed[0])}'
                        + (f' ({what})' if what else '') + ', returned before shutting its '
                        'messengers down, and ~AsyncMessenger then aborted on '
                        'ceph_assert(!did_bind)', failed[0], bound[0],
                        key=f'ceph_test_msgr: {test} failed at test_msgr.cc:{line}, then did_bind assert',
                        test=test, source_line=line)
    if ctx.facts.get('program') == 'ceph_test_rados':
        timed_out = ctx.search('teuthology.log',
                               r'Error: oid \d+ .*returned (error code|different error codes:).*-110\b'
                               r'|stderr:err -110$|Assertion details: r = -110', '-110')
        delay = ctx.search('teuthology.log',
                           r'dispatch[ _]delay[ _]probability: 0?\.0*[1-9]',
                           'delay probability', 'delay_probability')
        compression = ctx.search('teuthology.log',
                                 r'bluestore[ _]compression[ _]mode: (aggressive|force)',
                                 'compression mode', 'compression_mode')
        if timed_out and delay and compression:
            return done('dispatch-delay-op-timeout',
                        f'ceph_test_rados got -110 (ETIMEDOUT) from the client osd op timeout'
                        f'{at(timed_out[0])} and aborted: the OSDs had an injected dispatch delay '
                        'with compression\'s single op shard, which starves client ops on the op '
                        'queue under thrashing', timed_out[0], delay[0], compression[0],
                        key='ceph_test_rados: -110 with osd dispatch delay injection and compression',
                        program='ceph_test_rados', error='-110')
        if delay and compression:
            return done('dispatch-delay-op-timeout',
                        'ceph_test_rados hung waiting for in-flight ops and was killed'
                        f'{at(delay[0])}: the OSDs had an injected dispatch delay with '
                        'compression\'s single op shard, which starved the op queue and left '
                        'client ops stuck; without an osd op timeout the test could not abort '
                        'on -110 but waited until the watchdog killed it',
                        delay[0], compression[0],
                        key='ceph_test_rados: hung with osd dispatch delay injection and compression',
                        program='ceph_test_rados')
    # The failure reason names an OSD the watchdog barked about, and the cores name no
    # program: a crimson OSD's crash is then only in its own log.
    found = crimson_pipeline_wrong_core(ctx)
    if found:
        return found
    # Or the job failed only after the bark, on what it left (a ceph CLI call the killed
    # monitors could not answer): an OSD of the watchdog's first report then has the crash
    # in its own log, dated no later than the report.
    found = crimson_wrong_core_first_dead(ctx)
    if found:
        return found
    # Or the barked crimson OSD faulted with SIGSEGV in its mon client's auth handshake,
    # on a mon connection its hunt had just replaced (tracker 84453). Asked last, so the
    # jobs the checks above place keep their answer.
    found = crimson_mon_client_auth_segv(ctx)
    if found:
        return found
    # Or the crimson OSD that died first of the watchdog's first report aborted on
    # interval_map's insert assert as an EC client read completed that wanted more of its
    # shards than they hold: crimson's ECBackend::_read rounds reads up to whole stripes
    # past the object's end (tracker 84449). Asked after the others, so the jobs they place
    # keep their answer.
    found = crimson_ec_read_past_end(ctx)
    if found:
        return found
    # Or the crimson OSD that died first of the watchdog's first report aborted on
    # mini_flat_map's range check as its ECBackend::handle_rep_read_reply filed a sub-read
    # reply from a shard of its pool's second zone under the absolute shard (tracker 84448);
    # crash/signal/no-backtrace asks the same where teuthology names an OSD's core. Asked
    # after all the others, so the jobs they place keep their answer.
    found = crimson_ec_read_reply_range_check(ctx)
    if found:
        return found
    return unknown('none of the failures this node knows')
# learned: 2026-12-12 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844691, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845030, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844948, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845149, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845079, as Claude Code for aainscow, as the reviewer said
