"""Engage fixed-tick getter patch: table guards, lifted C shape, and the ARM64 the sites run.

Nothing here boots the game. The Unicorn checks run the exact replacement words against a
synthetic patch page, so they say what those instructions read and write, not what Unity's
clock does in a running title.
"""
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'recomp')]
import gen
import patches
from lifter import Lifter

TABLE = ROOT / 'recomp/patches-engage-v200.txt'
GETTER_B = 0x250cfb4      # tail branch of App.GameTime.get_VsyncFixedCount into the vsync-count icall
GETTER_BL = 0x250d010     # call in get_VsyncFixedTime to the count getter, patched to return the step in W0
VSYNC_GETTER = 0x32f9280  # main+032f9280, the icall both sites originally reach
STEP = 84                 # patch page offset the replacements read
PUBLISHED = 88            # patch page offset the tail replacement writes
CALLED = 120              # patch page offset the call replacement writes
STEP_VALUES = (0, 1, 2)


def table():
    return patches.load(TABLE, [('main', 0, 0x4000000)])


def page_word(offset):
    return 0xb9400000 | ((offset // 4) << 10) | (16 << 5)


def store_word(offset):
    """STR W0, [X16, #offset] as an unsigned-offset 32-bit store."""
    return 0xb9000000 | ((offset // 4) << 10) | (16 << 5) | 0


def branch_target(word, at):
    return at + ((((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000) << 2)


class TableTest(unittest.TestCase):
    def test_set_is_guarded_and_off_by_default(self):
        t = table()
        names = [s[0] for s in t.sets]
        # Looked up by name: other sets may follow engage_fixed, so neither the name nor the row is the last one.
        self.assertEqual(names.count('engage_fixed'), 1)
        fixed = next(s for s in t.sets if s[0] == 'engage_fixed')
        self.assertEqual(fixed[1:], ('TOTK_ENGAGE_FIXED', 0))
        self.assertEqual(t.builds['main'], '8c08b9719e085f91847b5e0f935d9488')

    def test_sites_are_the_verified_words(self):
        t = table()
        index = t.sets.index(('engage_fixed', 'TOTK_ENGAGE_FIXED', 0))
        self.assertEqual(store_word(PUBLISHED), 0xb9005a00)
        self.assertEqual(store_word(CALLED), 0xb9007a00)
        self.assertEqual(page_word(CALLED), 0xb9407a00)
        for offset, original, replacement in (
                (GETTER_B, 0x1437b0b3, [('page', 16), page_word(STEP), store_word(PUBLISHED), 0xD65F03C0]),
                (GETTER_BL, 0x9437b09c, [('page', 16), page_word(STEP), store_word(CALLED)])):
            with self.subTest(site=hex(offset)):
                patch_set, words, want = t.sites['main'][offset]
                self.assertEqual(patch_set, index)
                self.assertEqual(want, original)
                self.assertEqual(words, replacement)
                # The original is the branch the guard relies on: an unconditional branch (B) or a call (BL)
                # to the vsync-count icall, not an unrelated word.
                self.assertEqual(branch_target(original, offset), VSYNC_GETTER)
                self.assertEqual(original >> 26 in (0x05, 0x25), True)
                self.assertEqual(bool(original >> 31), offset == GETTER_BL)

    def test_existing_sites_are_untouched(self):
        t = table()
        # The frame-rate set and the resolution sets keep their original words.
        self.assertEqual(t.sites['main'][0x32f92d4][2], 0x2a0003f3)
        self.assertEqual(t.sites['main'][0x2a5e870][2], 0xbd402000)
        self.assertEqual(t.sites['main'][0x4afd8c][2], 0xb900c269)
        self.assertEqual(t.sites['main'][0x2cac230][2], 0xbd00ea60)
        for offset, (_, _, original) in t.sites['main'].items():
            if offset in (GETTER_B, GETTER_BL):
                continue
            self.assertNotIn(t.sets[t.sites['main'][offset][0]][0], ('engage_fixed',),
                             f'{offset:#x} must not join the fixed-tick set')

    def test_page_words_do_not_collide(self):
        # +64..75 are the Engage output/scene words (patches.py); the step and its published copies sit above them.
        self.assertGreaterEqual(STEP, 76)
        self.assertLessEqual(CALLED + 4, 4096)
        # The observational physics words are 92..119; +120 is the first word after them.
        self.assertEqual(CALLED, 120)
        self.assertGreaterEqual(CALLED, 120)
        self.assertGreater(PUBLISHED, STEP)
        self.assertNotEqual(PUBLISHED, CALLED)

    def test_adrp_reaches_the_patch_page(self):
        t = table()
        for offset in (GETTER_B, GETTER_BL):
            words = t.for_module('main', 0)[offset][1]
            self.assertEqual(words[0], patches.adrp(offset, t.page, 16))
            self.assertEqual(words[0] & 31, 16)
            self.assertEqual(words[0] & 0x9F000000, 0x90000000)
        self.assertGreaterEqual(t.page, 0x4000000, 'the page follows main')

    def test_check_guards_build_and_both_words(self):
        t = table()
        words = {a: site[2] for a, site in t.sites['main'].items()}
        mod = SimpleNamespace(base=0, nso=SimpleNamespace(build_id=t.builds['main']),
                              in_text=lambda a: a in words, word=words.__getitem__)
        patches.check(t, mod, 'main')

        bad = SimpleNamespace(base=0, nso=SimpleNamespace(build_id='00' * 32),
                              in_text=lambda a: a in words, word=words.__getitem__)
        with self.assertRaisesRegex(patches.PatchError, 'build ID'):
            patches.check(t, bad, 'main')

        for offset in (GETTER_B, GETTER_BL):
            # A different opcode at the same address, and a branch to a different target, both stop the check.
            for word in (0x1437b0b4, 0x1437b0b2, 0x9437b09c if offset == GETTER_B else 0x1437b09c):
                changed = dict(words)
                changed[offset] = word
                wrong = SimpleNamespace(base=0, nso=SimpleNamespace(build_id=t.builds['main']),
                                        in_text=lambda a: a in changed, word=changed.__getitem__)
                with self.subTest(site=hex(offset), word=hex(word)):
                    with self.assertRaisesRegex(patches.PatchError, 'expects'):
                        patches.check(t, wrong, 'main')


class UnicornTest(unittest.TestCase):
    """Runs the replacement words as written, with the patch page filled by the test."""

    CODE = 0x2500000     # holds the two patched sites

    def machine(self):
        """Code region around both sites, the table's patch page, and the original getter's return."""
        import unicorn as uc
        page = table().page
        mu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        mu.mem_map(self.CODE, 0x20000)
        mu.mem_map(page, 0x1000)
        mu.mem_map(VSYNC_GETTER & ~0xFFF, 0x1000)
        mu.mem_write(VSYNC_GETTER, struct.pack('<I', 0xD65F03C0))
        mu.mem_write(page + STEP, struct.pack('<I', 0x1234))
        mu.mem_write(page + PUBLISHED, struct.pack('<I', 0xdead))
        mu.mem_write(page + CALLED, struct.pack('<I', 0xbeef))
        return mu, page

    def test_tail_branch_returns_the_step_and_keeps_the_return(self):
        from unicorn import arm64_const as a
        t = table()
        code = t.for_module('main', 0)[GETTER_B][1]
        self.assertEqual(len(code), 4)
        for step in STEP_VALUES:
            with self.subTest(step=step):
                mu, page = self.machine()
                mu.mem_write(page + STEP, struct.pack('<I', step))
                mu.mem_write(GETTER_B, struct.pack('<4I', *code))
                # LR points at the instruction after the sequence, so the RET lands on `until` and stops.
                mu.reg_write(a.UC_ARM64_REG_X0, 0x5555)
                mu.reg_write(a.UC_ARM64_REG_X30, GETTER_B + 16)
                mu.reg_write(a.UC_ARM64_REG_SP, 0x3000)
                mu.emu_start(GETTER_B, GETTER_B + 16)
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X0) & 0xffffffff, step, 'W0 returns the step')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X16), page, 'the ADRP reaches the patch page')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_PC), GETTER_B + 16,
                                 'the sequence ends in RET, not a branch')
                self.assertEqual(struct.unpack('<I', mu.mem_read(page + PUBLISHED, 4))[0], step,
                                 '+88 holds the step the tail site returned')
                self.assertEqual(struct.unpack('<I', mu.mem_read(page + CALLED, 4))[0], 0xbeef,
                                 'the tail site does not write the call site word')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X30), GETTER_B + 16,
                                 'the replacement must not touch the return address')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_SP), 0x3000)
                self.assertEqual(struct.unpack('<I', mu.mem_read(page + STEP, 4))[0], step,
                                 'the step is read, not written')

    def test_tail_branch_original_still_branches_to_the_getter(self):
        from unicorn import arm64_const as a
        t = table()
        original = t.sites['main'][GETTER_B][2]
        mu, _ = self.machine()
        mu.mem_write(GETTER_B, struct.pack('<I', original))
        mu.emu_start(GETTER_B, VSYNC_GETTER, count=1)
        self.assertEqual(mu.reg_read(a.UC_ARM64_REG_PC), VSYNC_GETTER)

    def test_call_site_returns_the_step_and_falls_through(self):
        from unicorn import arm64_const as a
        t = table()
        code = t.for_module('main', 0)[GETTER_BL][1]
        self.assertEqual(len(code), 3, 'a call replacement is adrp, the load and one store, with no ret')
        for step in STEP_VALUES:
            with self.subTest(step=step):
                mu, page = self.machine()
                mu.mem_write(page + STEP, struct.pack('<I', step))
                mu.mem_write(GETTER_BL, struct.pack('<3I', *code))
                mu.reg_write(a.UC_ARM64_REG_X0, 0xffff)
                mu.reg_write(a.UC_ARM64_REG_X16, 0)
                mu.reg_write(a.UC_ARM64_REG_X30, 0x2f00)
                mu.reg_write(a.UC_ARM64_REG_SP, 0x3000)
                mu.emu_start(GETTER_BL, GETTER_BL + 12)
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X0) & 0xffffffff, step, 'W0 returns the step')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X16), page, 'the ADRP reaches the patch page')
                self.assertEqual(struct.unpack('<I', mu.mem_read(page + CALLED, 4))[0], step,
                                 '+120 holds the step the call site returned')
                self.assertEqual(struct.unpack('<I', mu.mem_read(page + PUBLISHED, 4))[0], 0xdead,
                                 'the call site does not write the tail site word')
                self.assertEqual(struct.unpack('<I', mu.mem_read(page + STEP, 4))[0], step,
                                 'the step is read, not written')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_PC), GETTER_BL + 12,
                                 'execution continues after the call site')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X30), 0x2f00, 'no call is made, so LR is untouched')
                self.assertEqual(mu.reg_read(a.UC_ARM64_REG_SP), 0x3000)

    def test_call_site_original_still_calls_the_getter(self):
        from unicorn import arm64_const as a
        t = table()
        original = t.sites['main'][GETTER_BL][2]
        mu, _ = self.machine()
        mu.mem_write(GETTER_BL, struct.pack('<I', original))
        mu.emu_start(GETTER_BL, VSYNC_GETTER, count=1)
        self.assertEqual(mu.reg_read(a.UC_ARM64_REG_PC), VSYNC_GETTER)
        self.assertEqual(mu.reg_read(a.UC_ARM64_REG_X30), GETTER_BL + 4, 'the original call links past the site')


class LiftedShapeTest(unittest.TestCase):
    """The generator's support for a patched tail branch, on a synthetic function."""

    def emitter(self, replacement, original=0x140003FF, target=0x2000):
        lifter = Lifter(0, 'c')
        words = {0x1000: 0xAA1F03E0, 0x1004: original}
        mod = SimpleNamespace(hi=0x1008, lifter=lifter, lift=lambda a: lifter.lift(words[a], a))
        t = patches.Table([('engage_fixed', 'TOTK_ENGAGE_FIXED', 0)],
                          {'main': {0x1004: (0, replacement, original)}}, 0x30000000)
        return gen.Emitter(mod, {0x1000, target}, t.for_module('main', 0))

    def test_off_and_on_arms_keep_the_original_flow(self):
        e = self.emitter([('page', 16), page_word(STEP), store_word(PUBLISHED), 0xD65F03C0])
        code = gen.chunk_text('synthetic', 0, e, [(0x1000, 0x1008)])
        self.assertIn('if (rt_patch_on[0])', code)
        self.assertIn('} else {', code)
        # The else arm is the original branch, taken as the generator always takes one.
        self.assertIn('__attribute__((musttail)) return f_2000(c);', code)
        self.assertNotIn('rt_dispatch', code)
        # The patched arm returns inside the function instead of branching.
        on = code.split('if (rt_patch_on[0])')[1].split('} else {')[0]
        self.assertIn('return;', on)
        self.assertIn('c->x[0] =', on)
        self.assertNotIn('rt_dispatch', on)
        self.assertEqual(e.stats['patched_tail_branches'], 1)

    def test_replacement_must_end_in_ret(self):
        e = self.emitter([('page', 16), page_word(STEP)])
        with self.assertRaisesRegex(patches.PatchError, 'ending in ret'):
            gen.chunk_text('synthetic', 0, e, [(0x1000, 0x1008)])

    def test_replacement_may_not_branch(self):
        e = self.emitter([('page', 16), 0x14000000, 0xD65F03C0])
        with self.assertRaisesRegex(patches.PatchError, 'ending in ret'):
            gen.chunk_text('synthetic', 0, e, [(0x1000, 0x1008)])

    def test_patched_branch_must_leave_the_function(self):
        e = self.emitter([('page', 16), page_word(STEP), 0xD65F03C0], original=0x14000000, target=0x1000)
        with self.assertRaisesRegex(patches.PatchError, 'does not leave the function'):
            gen.chunk_text('synthetic', 0, e, [(0x1000, 0x1008)])

    def test_operations_may_not_come_after_the_ret(self):
        e = self.emitter([('page', 16), 0xD65F03C0, page_word(STEP)])
        with self.assertRaisesRegex(patches.PatchError, 'ending in ret'):
            gen.chunk_text('synthetic', 0, e, [(0x1000, 0x1008)])

    def test_continuations_keep_the_nonlocal_return_check(self):
        """With --continuations a guest RET must still pass rt_guest_resume when LR or SP changed."""
        lifter = Lifter(0, 'c')
        words = {0x1000: 0xAA1F03E0, 0x1004: 0x140003FF}
        mod = SimpleNamespace(hi=0x1008, image=b'', nso=SimpleNamespace(eh_start=0), lifter=lifter,
                              lift=lambda a: lifter.lift(words[a], a))
        t = patches.Table([('engage_fixed', 'TOTK_ENGAGE_FIXED', 0)],
                          {'main': {0x1004: (0, [('page', 16), page_word(STEP), 0xD65F03C0], 0x140003FF)}},
                          0x30000000)
        e = gen.Emitter(mod, {0x1000, 0x2000}, t.for_module('main', 0), continuations=True)
        code = gen.chunk_text('synthetic', 0, e, [(0x1000, 0x1008)])
        on = code.split('if (rt_patch_on[0])')[1].split('} else {')[0]
        self.assertIn('rt_guest_resume(c, c->x[30])', on)
        self.assertIn('return;', on)


if __name__ == '__main__':
    unittest.main()
