"""The engage_physics patch set: observational Unity physics diagnostics, using synthetic inputs only.

Nothing here boots the game or reads game data. Each check either parses the patch table or runs the
table's own ARM64 words in Unicorn, so a pass says what the patched instructions store into the patch
page, not what Engage does while it runs.

Contract under test (recomp/patches-engage-v200.txt, set engage_physics, runtime/frame_rate.c):

* the set is off by default and switched by TOTK_ENGAGE_PHYS_TRACE, so it is a diagnostic, not a change;
* every site still runs its own original instruction exactly once, so a switched-off set behaves as shipped;
* the only writes go to patch page bytes 92..119: +96 the argument GameTime.UpdateTimeScale received,
  +92 the fixedDeltaTime it derived from it, +100..+116 one entry counter per FixedUpdate driver;
* no site writes guest memory of its own and the scratch register x17 is caller-saved.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'recomp'))
import patches

TABLE = ROOT / 'recomp/patches-engage-v200.txt'

# The five FixedUpdate entry sites and the patch page offset of each driver's entry counter.
COUNTERS = {
    0x01fe35f0: ('SolverManager', 100),
    0x02972cf0: ('GrounderFBBIK', 104),
    0x032fe5b0: ('CinemachineTargetGroup', 108),
    0x02b938e0: ('AsyncFixedUpdateTrigger', 112),
    0x03034760: ('ObservableFixedUpdateTrigger', 116),
}
TIMESCALE = 0x0250caa4   # GameTime.UpdateTimeScale: the FMUL that turns the argument into fixedDeltaTime
ARG_OFFSET, FIXED_OFFSET = 96, 92
PAGE_WORDS = {ARG_OFFSET, FIXED_OFFSET} | {off for _, off in COUNTERS.values()}
STACK = 0x20000000       # a mapped stack, because the entry sites start with the guest's own frame push


def load():
    # A main slot large enough for the patch page that patches.load places after it.
    return patches.load(TABLE, [('main', 0, 0x4000000)])


def site_index(table):
    return next(i for i, s in enumerate(table.sets) if s[0] == 'engage_physics')


def sites(table):
    """{offset: (original word, [replacement words])} for the engage_physics set only.

    The words come from ``for_module``, so ``@page:x16`` is already the real ADRP for the site's address.
    """
    index = site_index(table)
    resolved = {a: words for a, (k, words) in table.for_module('main', 0).items() if k == index}
    return {off: (orig, resolved[off]) for off, (k, _, orig) in table.sites['main'].items() if k == index}


def bits(value):
    """A float's bit pattern, which is what Unicorn takes for an S register."""
    return struct.unpack('<I', struct.pack('<f', value))[0]


def word(raw):
    """One 4-byte word from a memory read."""
    return struct.unpack('<I', bytes(raw[:4]))[0]


def as_float(raw):
    return struct.unpack('<f', bytes(raw[:4]))[0]


def run(words, page, start, regs=None, page_words=None):
    """Runs words at start against a mapped patch page and stack, and returns the emulator for inspection."""
    import unicorn as uc
    from unicorn import arm64_const as a

    mu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    mu.mem_map(start & ~0xFFF, 0x2000)   # the site's own page, plus the next one for a store that runs past it
    mu.mem_map(page, 4096)
    mu.mem_map(STACK, 0x1000)            # the guest's stack and the object x0 points at
    mu.mem_write(start, struct.pack('<' + 'I' * len(words), *words))
    for offset, value in (page_words or {}).items():
        mu.mem_write(page + offset, struct.pack('<I', value))
    # Whatever the original instruction needs: a valid stack and a readable object, as the guest has at that point.
    mu.reg_write(a.UC_ARM64_REG_SP, STACK + 0x800)
    mu.reg_write(a.UC_ARM64_REG_X0, STACK)
    mu.reg_write(a.UC_ARM64_REG_X29, STACK + 0x400)
    mu.reg_write(a.UC_ARM64_REG_X30, 0x1000)
    for reg, value in (regs or {}).items():
        mu.reg_write(reg, value)
    mu.emu_start(start, start + 4 * len(words))
    return mu


class EngagePhysicsTest(unittest.TestCase):
    def test_set_is_a_diagnostic_switch(self):
        entry = next(s for s in load().sets if s[0] == 'engage_physics')
        self.assertEqual(entry, ('engage_physics', 'TOTK_ENGAGE_PHYS_TRACE', 0),
                         'the set must default to off and be switched by TOTK_ENGAGE_PHYS_TRACE')

    def test_every_site_keeps_its_own_instruction(self):
        table = load()
        found = sites(table)
        self.assertEqual(set(found), {TIMESCALE, *COUNTERS},
                         'the set must hold the GameTime site and the five FixedUpdate sites only')
        for off in found:
            with self.subTest(site=hex(off)):
                original, words = found[off]
                raw = table.sites['main'][off][1]
                self.assertEqual(sum(1 for w in raw if w == original), 1,
                                 'the site must still run its own original instruction, exactly once')
                self.assertIn(('page', 16), raw, 'the site must reach the patch page with an adrp x16')
                self.assertLessEqual(len(words), 5, 'a site stays short enough to read')

    def test_sites_write_only_the_documented_page_words(self):
        page = load().page
        for off, (_, words) in sites(load()).items():
            with self.subTest(site=hex(off)):
                mu = run(words, page, off)
                written = {delta for delta in range(0, 4096, 4) if word(mu.mem_read(page + delta, 4))}
                allowed = {ARG_OFFSET, FIXED_OFFSET} if off == TIMESCALE else {COUNTERS[off][1]}
                self.assertLessEqual(written, allowed,
                                     f'the site wrote page words outside its own: {sorted(written - allowed)}')

    def test_writes_stay_inside_page_bytes_92_to_119(self):
        # +120 belongs to the fixed-step call site (engage_fixed); no physics store may reach it or anything after.
        page = load().page
        for off, (_, words) in sites(load()).items():
            with self.subTest(site=hex(off)):
                mu = run(words, page, off)
                written = {delta for delta in range(0, 4096, 4) if word(mu.mem_read(page + delta, 4))}
                for delta in written:
                    self.assertGreaterEqual(delta, 92, f'the site wrote page byte {delta}')
                    self.assertLessEqual(delta + 4, 120, f'the site wrote page byte {delta}')
                self.assertNotIn(120, written, 'a physics store collides with the fixed-step call word')

    def test_timescale_site_records_the_argument_then_the_derived_step(self):
        from unicorn import arm64_const as a

        page = load().page
        original, words = sites(load())[TIMESCALE]
        for argument in (1.0, 2.0, 0.5, 0.25):
            with self.subTest(argument=argument):
                # The shipped instruction's own result is the fixedDeltaTime the site must store at +92.
                shipped = run([original], page, TIMESCALE, {a.UC_ARM64_REG_S0: bits(argument)})
                fixed = as_float(struct.pack('<Q', shipped.reg_read(a.UC_ARM64_REG_S0)))
                patched = run(words, page, TIMESCALE, {a.UC_ARM64_REG_S0: bits(argument)})
                self.assertEqual(as_float(patched.mem_read(page + ARG_OFFSET, 4)), argument,
                                 'the page holds the argument the guest called UpdateTimeScale with')
                self.assertEqual(as_float(patched.mem_read(page + FIXED_OFFSET, 4)), fixed,
                                 'the page holds the fixedDeltaTime the original multiply produced')
                self.assertEqual(patched.reg_read(a.UC_ARM64_REG_S0),
                                 shipped.reg_read(a.UC_ARM64_REG_S0),
                                 'the site leaves the guest register it used exactly as shipped')
        # The argument and the derived step differ for the scaling factor this diagnostic is about.
        patched = run(words, page, TIMESCALE, {a.UC_ARM64_REG_S0: bits(2.0)})
        self.assertNotEqual(as_float(patched.mem_read(page + ARG_OFFSET, 4)),
                            as_float(patched.mem_read(page + FIXED_OFFSET, 4)),
                            'a 2x time scale must not report the same argument and fixed step')

    def test_counter_sites_count_their_own_entries_only(self):
        page = load().page
        found = sites(load())
        offsets = sorted(off for _, off in COUNTERS.values())
        self.assertEqual(len(set(offsets)), len(offsets), 'each driver needs its own counter word')
        self.assertEqual(len(PAGE_WORDS), 7, 'two step floats and five counters')
        for off, (name, counter) in COUNTERS.items():
            with self.subTest(site=name):
                mu = run(found[off][1], page, off)
                self.assertEqual(word(mu.mem_read(page + counter, 4)), 1, 'one entry is one count')
                for other in offsets:
                    if other != counter:
                        self.assertEqual(word(mu.mem_read(page + other, 4)), 0,
                                         f'{name} wrote another driver\'s counter')
                # An entry into a running session keeps counting from the value already in the page.
                mu = run(found[off][1], page, off, page_words={counter: 41})
                self.assertEqual(word(mu.mem_read(page + counter, 4)), 42)
                # The counter is unsigned and wraps like a plain 32-bit add.
                mu = run(found[off][1], page, off, page_words={counter: 0xFFFFFFFF})
                self.assertEqual(word(mu.mem_read(page + counter, 4)), 0)

    def test_off_set_leaves_the_page_untouched(self):
        # The runtime reports the page as it is, so a set that was never switched on must leave it empty.
        page = load().page
        for off, (orig, _) in sites(load()).items():
            with self.subTest(site=hex(off)):
                mu = run([orig], page, off)
                self.assertEqual(bytes(mu.mem_read(page, 4096)), b'\0' * 4096)


if __name__ == '__main__':
    unittest.main()
