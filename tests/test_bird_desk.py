"""邮商异语题签检索处 · 鸟票来信查签条的完整场景回归。

覆盖：2048 条题签与十六鸟中英核准对、短名/整条题签、唯一鸟名双语回票
与另一语核准题签、同名二选一与层别诚实标注、来信号开签/读回/断线重试
幂等、角色边界、晚到改名的译签失效级联与旧签快照、32 查 p95<=12ms。
"""
import math
import time

from domain.bird_catalog import BIRDS, CATALOG_LABEL_COUNT
from runtime.storage import connect
from tests.setup_case import Scenario


def p95_nearest(values):
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


class BirdDeskTests(Scenario):
    def test_catalog_has_exactly_2048_labels_and_16_birds(self):
        summary = self.call('browse-bird-label', {'limit': 1}, 'viewer')
        self.assertEqual(summary['total'], CATALOG_LABEL_COUNT)
        with connect(self.path) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM bird_labels').fetchone()[0], 2048)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bird_labels WHERE kind='core'").fetchone()[0], 32)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bird_labels WHERE kind='clue'").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bird_labels WHERE kind='filler'").fetchone()[0], 2014)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM bird_stamps').fetchone()[0], 16)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM bird_names').fetchone()[0], 32)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM bird_translations').fetchone()[0], 16)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bird_translations WHERE status='approved'").fetchone()[0], 16)

    def test_anchor_example_short_name_and_full_label(self):
        # 来信写短名“燕子”：命中同名裁决（套票线索），不是照抄整条的单枚路径。
        short = self.call('find-bird-name', {'locale': 'zh', 'query': '燕子'}, 'viewer')
        self.assertEqual(short['status'], 'adjudicated')
        # 照抄整条中文题签“枝头燕子”：唯一核准确指 BIRD-01 单枚及英文译签。
        full = self.call('find-bird-name', {'locale': 'zh', 'query': '枝头燕子'}, 'viewer')
        self.assertEqual(full['status'], 'resolved')
        self.assertEqual(full['stamp_code'], 'BIRD-01')
        self.assertEqual(full['counterpart']['locale'], 'en')
        self.assertEqual(full['counterpart']['phrase'], 'Swallow on a Branch')

    def test_fifteen_unique_bird_names_resolve_in_both_languages_with_approved_counterpart(self):
        for index, (code, zh, en, zh_phrase, en_phrase) in enumerate(BIRDS, start=1):
            if code == 'BIRD-01':
                continue  # 燕子是同名裁决场景，另测
            for locale, query, other_locale, other_phrase in (
                ('zh', zh, 'en', en_phrase),
                ('en', en, 'zh', zh_phrase),
            ):
                with self.subTest(code=code, locale=locale, query=query):
                    result = self.call('find-bird-name', {'locale': locale, 'query': query}, 'viewer')
                    self.assertEqual(result['status'], 'resolved')
                    self.assertEqual(result['granularity'], 'stamp')
                    self.assertEqual(result['stamp_code'], code)
                    counterpart = result['counterpart']
                    self.assertIsNotNone(counterpart)
                    self.assertEqual(counterpart['locale'], other_locale)
                    self.assertEqual(counterpart['phrase'], other_phrase)
                    self.assertEqual(counterpart['translation_status'], 'approved')
                    self.assertTrue(counterpart['valid'])
                    self.assertEqual(counterpart['status'], 'approved')

    def test_every_bird_name_in_both_languages_returns_a_slip(self):
        for _, zh, en, _, _ in BIRDS:
            for locale, query in (('zh', zh), ('en', en)):
                result = self.call('find-bird-name', {'locale': locale, 'query': query}, 'viewer')
                self.assertIn(result['status'], ('resolved', 'adjudicated'))
                self.assertTrue(result['clue'])

    def test_dirty_punctuation_and_unknown_name(self):
        dirty = self.call('find-bird-name', {'locale': 'zh', 'query': '... ?'}, 'viewer')
        self.assertEqual(dirty['status'], 'dirty_label')
        unknown = self.call('find-bird-name', {'locale': 'zh', 'query': '不存在的鸟名鵺'}, 'viewer')
        self.assertEqual(unknown['status'], 'unmatched')

    def test_homonym_slip_holds_one_sourced_clue_at_set_layer(self):
        opened = self.call('open-bird-letter', {
            'letter_no': 'LET-HOMO-1', 'locale': 'zh', 'query': '燕子'}, 'operator')
        self.assertFalse(opened['replayed'])
        self.assertEqual(len(opened['slips']), 1)
        slip = opened['slips'][0]
        self.assertEqual(slip['status'], 'adjudicated')
        # 回信只放得下一条有出处的线索。
        self.assertEqual(len(slip['clues']), 1)
        chosen = slip['clue']
        self.assertEqual(chosen['label_code'], 'BL-SW-AL-01')
        self.assertEqual(chosen['source_kind'], 'album')
        self.assertGreaterEqual(chosen['certainty'], 0.95)
        # 签上写清能查到哪一层：中选的是馆藏原册套票，只能到整套。
        self.assertEqual(slip['scope'], 'series')
        self.assertEqual(slip['granularity'], 'set')
        self.assertEqual(slip['level'], 'whole_set')
        self.assertIsNone(slip['stamp_code'])
        self.assertIsNone(chosen['stamp_code'])
        self.assertEqual(slip['set_code'] if 'set_code' in slip else chosen['set_code'],
                         'BSET-SWALLOW-01')
        self.assertEqual(chosen['set_code'], 'BSET-SWALLOW-01')
        self.assertIn('整套', chosen['layer_description'])
        # 另一条邮商手记单枚线索进入裁决候选，但没有被放进回信。
        candidates = slip['adjudication']['candidates']
        by_code = {c['label_code']: c for c in candidates}
        self.assertIn('BL-SW-NB-01', by_code)
        self.assertEqual(by_code['BL-SW-NB-01']['granularity'], 'stamp')
        self.assertEqual(slip['adjudication']['selected_label'], 'BL-SW-AL-01')
        # 审计行记录了裁决。
        with connect(self.path) as conn:
            row = conn.execute(
                "SELECT chosen_label,chosen_granularity,candidate_json FROM bird_clue_adjudications "
                "WHERE letter_no='LET-HOMO-1'").fetchone()
            self.assertEqual(row['chosen_label'], 'BL-SW-AL-01')
            self.assertEqual(row['chosen_granularity'], 'set')

    def test_letter_open_then_read_back_by_signal(self):
        body = {'letter_no': 'LET-READ-1', 'locale': 'en', 'query': 'Magpie'}
        opened = self.call('open-bird-letter', body, 'operator')
        slip = opened['slips'][0]
        self.assertEqual(slip['stamp_code'], 'BIRD-06')
        self.assertEqual(slip['counterpart']['locale'], 'zh')
        self.assertEqual(slip['counterpart']['phrase'], '梅枝喜鹊')
        read_back = self.call('get-bird-letter', {'letter_no': 'LET-READ-1'}, 'viewer')
        self.assertEqual(read_back['slips'], opened['slips'])
        listing = self.call('browse-bird-letter', {}, 'viewer')
        self.assertIn('LET-READ-1', [item['letter_no'] for item in listing['items']])

    def test_retry_with_same_signal_does_not_add_slips(self):
        body = {'letter_no': 'LET-RETRY-1', 'locale': 'zh', 'query': '翠鸟'}
        first = self.call('open-bird-letter', body, 'operator')
        second = self.call('open-bird-letter', body, 'operator')
        self.assertTrue(second['replayed'])
        self.assertEqual(second['status'], 'replayed')
        self.assertEqual(second['slips'], first['slips'])
        # 断线后用原来信号重试：签条与来信信封都只有一条。
        with connect(self.path) as conn:
            self.assertEqual(conn.execute(
                'SELECT COUNT(*) FROM bird_letters WHERE letter_no=?', ('LET-RETRY-1',)).fetchone()[0], 1)
            self.assertEqual(conn.execute(
                'SELECT COUNT(*) FROM bird_slips WHERE letter_no=?', ('LET-RETRY-1',)).fetchone()[0], 1)
            self.assertEqual(conn.execute(
                'SELECT replay_count FROM bird_letters WHERE letter_no=?',
                ('LET-RETRY-1',)).fetchone()['replay_count'], 1)
        # 报信号读回仍是原结果。
        again = self.call('get-bird-letter', {'letter_no': 'LET-RETRY-1'}, 'viewer')
        self.assertEqual(again['slips'], first['slips'])

    def test_same_signal_different_body_is_conflict(self):
        self.call('open-bird-letter', {'letter_no': 'LET-CONF-1', 'query': '麻雀'}, 'operator')
        self.rejected('open-bird-letter',
                      {'letter_no': 'LET-CONF-1', 'query': '鸽子'}, 'letter_conflict', 'operator')
        self.rejected('get-bird-letter', {'letter_no': 'LET-MISSING'}, 'unknown_reference', 'viewer')

    def test_one_letter_can_carry_several_names(self):
        opened = self.call('open-bird-letter', {'letter_no': 'LET-MULTI-1', 'names': [
            {'query': '燕子', 'locale': 'zh'}, {'query': 'Sparrow', 'locale': 'en'}, '喜鹊']},
            'operator')
        self.assertEqual([s['query'] for s in opened['slips']], ['燕子', 'Sparrow', '喜鹊'])
        self.assertEqual([s['status'] for s in opened['slips']],
                         ['adjudicated', 'resolved', 'resolved'])
        with connect(self.path) as conn:
            self.assertEqual(conn.execute(
                'SELECT COUNT(*) FROM bird_slips WHERE letter_no=?', ('LET-MULTI-1',)).fetchone()[0], 3)

    def test_role_boundaries(self):
        self.rejected('open-bird-letter', {'letter_no': 'LET-ROLE-1', 'query': '麻雀'},
                      'forbidden', 'viewer')
        self.rejected('register-bird-rename',
                      {'name_code': 'BN-SPARROW-ZH', 'new_name': '家雀'},
                      'forbidden', 'viewer')
        # viewer 可以查和读回。
        result = self.call('find-bird-name', {'locale': 'zh', 'query': '麻雀'}, 'viewer')
        self.assertEqual(result['stamp_code'], 'BIRD-14')
        self.call('open-bird-letter', {'letter_no': 'LET-ROLE-2', 'query': '麻雀'}, 'operator')
        self.assertEqual(self.call('get-bird-letter', {'letter_no': 'LET-ROLE-2'}, 'viewer')['letter_no'],
                         'LET-ROLE-2')

    def test_late_rename_invalidates_only_old_name_translation_and_freezes_old_slip(self):
        # 改名前馆员已凭“仙鹤”开出签条，快照里是当时核准的英文译签。
        old_letter = self.call('open-bird-letter', {
            'letter_no': 'LET-CRANE-OLD', 'locale': 'zh', 'query': '仙鹤'}, 'operator')
        frozen_slip = old_letter['slips'][0]
        self.assertEqual(frozen_slip['stamp_code'], 'BIRD-12')
        self.assertEqual(frozen_slip['counterpart']['translation_status'], 'approved')
        self.assertTrue(frozen_slip['counterpart']['valid'])

        # 晚到的改名记录入册：仙鹤 -> 丹顶鹤。
        renamed = self.call('register-bird-rename', {
            'name_code': 'BN-RED-CROWNED-CRANE-ZH', 'new_name': '丹顶鹤',
            'source': '晚到改名记录 · 馆藏改名册第 7 页'}, 'operator')
        self.assertEqual(renamed['status'], 'renamed')
        self.assertEqual(renamed['old_name'], '仙鹤')
        self.assertEqual(renamed['new_name'], '丹顶鹤')
        self.assertEqual(renamed['invalidated_codes'], ['BTR-RED-CROWNED-CRANE'])
        # 其他十五枚邮票的译签照常可用。
        self.assertTrue(renamed['other_translations_ok'])
        self.assertEqual(len(renamed['other_translations_approved']), 15)
        self.assertEqual(renamed['approved_translation_count'], 15)

        translation = self.call('get-bird-translation',
                                {'code': 'BTR-RED-CROWNED-CRANE'}, 'viewer')
        self.assertEqual(translation['status'], 'invalidated')
        self.assertIn('仙鹤', translation['invalidated_reason'])
        statuses = self.call('browse-bird-translation', {'limit': 32}, 'viewer')
        self.assertEqual((statuses['approved'], statuses['invalidated']), (15, 1))

        # 原签仍能查出当时选的线索，且快照中的译签仍停留在核准状态。
        read_back = self.call('get-bird-letter', {'letter_no': 'LET-CRANE-OLD'}, 'viewer')
        self.assertEqual(read_back['slips'][0], frozen_slip)
        self.assertEqual(read_back['slips'][0]['counterpart']['translation_status'], 'approved')

        # 在线检索：旧名与新名都指向 BIRD-12，但靠旧名核准的译签已标明失效。
        old_query = self.call('find-bird-name', {'locale': 'zh', 'query': '仙鹤'}, 'viewer')
        self.assertEqual(old_query['stamp_code'], 'BIRD-12')
        self.assertEqual(old_query['counterpart']['translation_status'], 'invalidated')
        self.assertFalse(old_query['counterpart']['valid'])
        new_query = self.call('find-bird-name', {'locale': 'zh', 'query': '丹顶鹤'}, 'viewer')
        self.assertEqual(new_query['stamp_code'], 'BIRD-12')
        self.assertEqual(new_query['counterpart']['status'], 'invalidated')

        # 其他邮票的译签不受影响。
        oriole = self.call('find-bird-name', {'locale': 'zh', 'query': '黄鹂'}, 'viewer')
        self.assertEqual(oriole['counterpart']['translation_status'], 'approved')
        self.assertTrue(oriole['counterpart']['valid'])

        # 改名与译签失效都留了修订证据。
        name_history = self.call('revisions-bird-name',
                                  {'code': 'BN-RED-CROWNED-CRANE-ZH'}, 'operator')
        self.assertIn('renamed', [r['action'] for r in name_history['revisions']])
        tr_history = self.call('revisions-bird-translation',
                              {'code': 'BTR-RED-CROWNED-CRANE'}, 'operator')
        self.assertIn('invalidated', [r['action'] for r in tr_history['revisions']])
        with connect(self.path) as conn:
            self.assertEqual(conn.execute(
                "SELECT old_name,new_name FROM bird_rename_records WHERE code=?",
                (renamed['rename_code'],)).fetchone()['new_name'], '丹顶鹤')

    def test_rename_by_old_name_and_bird_code_alias_payload(self):
        result = self.call('register-bird-rename', {
            'bird_code': 'BIRD-15', 'old_name': '鸽子', 'locale': 'zh',
            'new_name': '家鸽', 'source': '邮商来信附改名条'}, 'operator')
        self.assertEqual(result['invalidated_codes'], ['BTR-DOVE'])
        translation = self.call('get-bird-translation', {'code': 'BTR-DOVE'}, 'viewer')
        self.assertEqual(translation['status'], 'invalidated')
        # 未涉及的燕子套票裁决与其他译签仍正常。
        swallow = self.call('find-bird-name', {'locale': 'zh', 'query': '燕子'}, 'viewer')
        self.assertEqual(swallow['clue']['set_code'], 'BSET-SWALLOW-01')

    def test_stale_rename_revision_rejected(self):
        self.rejected('register-bird-rename', {
            'name_code': 'BN-SPARROW-ZH', 'new_name': '家雀', 'if_revision': 99},
            'stale_revision', 'operator')
        # 被拒绝的改名没有入册，麻雀译签仍核准。
        translation = self.call('get-bird-translation', {'code': 'BTR-SPARROW'}, 'viewer')
        self.assertEqual(translation['status'], 'approved')

    def test_32_name_lookups_p95_within_12ms(self):
        cases = []
        for index, (_, zh, en, _, _) in enumerate(BIRDS, start=1):
            cases.append((f'ZH{index:02d}', 'zh', zh))
            cases.append((f'EN{index:02d}', 'en', en))
        self.assertEqual(len(cases), 32)
        # 与压测脚本一致的预热。
        self.call('find-bird-name', {'locale': 'zh', 'query': '燕子'}, 'viewer')
        durations = []
        for tag, locale, query in cases:
            started = time.perf_counter()
            response = self.call('open-bird-letter', {
                'letter_no': f'PERF-{tag}', 'locale': locale, 'query': query}, 'operator')
            durations.append(time.perf_counter() - started)
            self.assertEqual(len(response['slips']), 1)
        p95_ms = p95_nearest(durations) * 1000
        self.assertLessEqual(
            p95_ms, 12.0,
            msg=f'p95={p95_ms:.3f}ms max={max(durations) * 1000:.3f}ms '
                f'durations={[round(d * 1000, 2) for d in durations]}')
