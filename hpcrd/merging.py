"""Bayesian model merging for stochastic context-free grammars, as published. No KATO here.

Stolcke and Omohundro (1994), "Inducing probabilistic grammars by Bayesian model merging",
ICGI-94, https://arxiv.org/abs/cmp-lg/9409010. The detail is in Stolcke (1994), "Bayesian
learning of probabilistic language models", PhD thesis, Berkeley, chapter 4,
https://www1.icsi.berkeley.edu/ftp/pub/speech/stolcke/thesis.pdf. Section numbers below are the
thesis's.

The grammar (4.2.1, "simple normal form"). A production is a nonterminal and either a run of one
or more nonterminals, or one terminal. Every production carries a count: how often the samples
use it.

Taking a sample in (4.3.1). A sample becomes one production of the start symbol, with one
nonterminal standing for each terminal. The thesis makes a new nonterminal for every position and
then merges those that stand for the same terminal, which costs nothing; here the nonterminal of
a terminal is made once (`pre`).

The two steps (4.3.1).
    merge(X, Y)    X and Y become one nonterminal, everywhere. Productions that are now the same
                   become one and their counts add. A production Z -> Z is dropped, its count
                   with it.
    chunk(X1..Xk)  A new nonterminal Y with the one production Y -> X1..Xk takes the place of
                   that run wherever it stands. A run that is already the one production of a
                   nonterminal is given that nonterminal again (4.3.6.3).

The judge (4.3.4, 3.4.3): the posterior of the grammar's structure, in bits.
    prior        2 ** -(description length). A production of k nonterminals is k + 1 symbols (the
                 last ends it) and a symbol costs log2(N + 1) bits, N the number of nonterminals.
                 A production of one terminal costs log2(number of terminals) bits.
    likelihood   For every nonterminal, the probability of its counts with the probabilities of
                 its productions integrated out under a symmetric Dirichlet prior of total weight
                 alpha0 = 1.0 over the productions it has. Counts are added when productions
                 become one; the samples are not parsed again (3.4.3).
    weight       The description length is multiplied by a weight (3.4.4, lambda); 1.0 as
                 published for the formal languages.

The search (4.3.5, 3.4.5). Best first: of every merge and every chunk, take the one that leaves
the highest posterior; stop when `lookahead` steps in a row have not brought a new best, and go
back to the best. Beam search: keep the best few grammars and extend them all.

Two readings of the thesis are mine. Its text has a symbol cost "log |N|+1 bits" without
brackets; the same prior for hidden Markov models is written with the end mark as one more
symbol to tell apart, log(|Q| + 1), and that is the reading here (`symbol_cost` has the other).
And a run that stands twice in one production adds that production's count twice to the new
nonterminal's count, since the count says how often a production is used.

Everything is deterministic. There is no random number, sums are exact (math.fsum), and equal
scores are settled by the order in which the nonterminals were made.
"""
import math
from collections import Counter

START = 'S'
LN2 = math.log(2.0)
CLOSE = 9           # scores are compared after rounding to this many decimals of a bit


def pre(token):
    """The nonterminal that stands for one terminal."""
    return f"<{token}>"


def runs_in(rhs, lengths):
    """How often every run of symbols stands in `rhs`, an occurrence that overlaps an earlier one of the same run not counted."""
    found = Counter()
    for length in lengths:
        ends = {}
        for i in range(len(rhs) - length + 1):
            run = rhs[i:i + length]
            if ends.get(run, 0) <= i:
                found[run] += 1
                ends[run] = i + length
    return found


def replaced(rhs, run, name):
    """`rhs` with `name` in place of each occurrence of `run`, from the left, and the number of occurrences."""
    out, i, n, k = [], 0, 0, len(run)
    while i < len(rhs):
        if rhs[i:i + k] == run:
            out.append(name)
            i += k
            n += 1
        else:
            out.append(rhs[i])
            i += 1
    return tuple(out), n


def evidence(shape, total, alpha0):
    """The log probability (nats) of one nonterminal's counts, its production probabilities integrated out.

    `shape`: {count: how many productions have that count}. One production is certain: 0.
    """
    n = sum(shape.values())
    if n < 2:
        return 0.0
    a = alpha0 / n
    base = math.lgamma(a)
    return math.fsum([math.lgamma(alpha0), -math.lgamma(total + alpha0)]
                     + [many * (math.lgamma(count + a) - base) for count, many in sorted(shape.items())])


class Grammar:
    def __init__(self, alpha0=1.0, weight=1.0, lexical_merging=False, single_chunks=False, longest_chunk=None,
                 symbol_cost='log(N+1)', wide=False, lowest=8, blind_merges=True):
        """`lexical_merging`: may a nonterminal that stands for a terminal be merged. The thesis kept
        terminals and their nonterminals one to one for the formal languages (4.5.1): False.
        `single_chunks`: may a single nonterminal be chunked, which the thesis allowed there: it is how
        `S -> a` can come about when terminals keep their own nonterminals.
        `longest_chunk`: the longest run tried as a chunk; None for any length.
        `wide`: for a grammar too large to try every pair of nonterminals at every step. The merges
        tried are then (a) every pair that would make two productions the same by changing one symbol,
        or that share a production, found from an index kept as the grammar changes; and (b), of the
        pairs that make nothing the same, the ones that can cost least: the `lowest` least-used
        nonterminals of one production with each other, every nonterminal of several productions with
        the least-used of those, and those of several productions with each other. A pair that would
        make two productions the same only by changing two or more symbols at once is scored as (b).
        `blind_merges`: not the thesis's, and on unless turned off. False leaves out every merge of two
        nonterminals that nothing in the grammar brings together: no two productions differ in just
        that place, they share no production, neither is the other's. It is here to measure what such
        merges do; the published search has no such limit."""
        self.alpha0, self.weight = alpha0, weight
        self.lexical_merging, self.single_chunks, self.longest_chunk = lexical_merging, single_chunks, longest_chunk
        self.symbol_cost = symbol_cost
        self.wide, self.lowest, self.blind_merges = wide, lowest, blind_merges
        self.holes = {}                 # (lhs, a run with one place left open) -> the symbols seen at that place
        self.near = Counter()           # pair of nonterminals -> the places and productions that bring them together
        self.repeated = set()           # runs that stand twice or more
        self.stamp = Counter()          # nonterminal -> how often its productions have changed
        self.pooled = {}                # pair -> (stamps, the evidence lost by pooling their productions)
        self.rules = {}                 # nonterminal -> {run of nonterminals: count}
        self.words = {}                 # nonterminal -> {terminal: count}
        self.order = {START: 0}         # nonterminal -> the order it was made in
        self.uses = {}                  # nonterminal -> the productions (lhs, rhs) with it on the right
        self.heads = {}                 # run -> the nonterminals with that run as a production
        self.runs = Counter()           # run -> occurrences over the productions
        self.shape = {}                 # nonterminal -> {count: productions with that count}
        self.fan = {}                   # nonterminal -> how many productions it has
        self.holders = {}               # terminal -> the nonterminals with a production to it
        self.total = Counter()          # nonterminal -> the sum of its counts
        self.symbols = 0                # symbols in the productions of nonterminals, an end mark for each
        self.lexical = 0                # productions of one terminal
        self.terminals = Counter()      # terminal -> productions that hold it
        self.terms = {}                 # nonterminal -> its evidence, when worked out
        self.made = 0                   # chunks named so far
        self.steps = []                 # the steps taken: ('merge', x, y, kept) or ('chunk', run, name)
        self.blind = 0                  # merges of two nonterminals that nothing in the grammar brought together

    # -- the grammar's parts ------------------------------------------------------------------
    def names(self):
        """The nonterminals, in the order they were made."""
        return sorted(self.fan, key=self.order.get)

    def size(self):
        return len(self.fan)

    def expansions(self, name):
        return self.fan.get(name, 0)

    def _count(self, name, count, sign):
        shape = self.shape.setdefault(name, Counter())
        shape[count] += sign
        if not shape[count]:
            del shape[count]
        self.total[name] += sign * count
        self.stamp[name] += 1
        self.fan[name] = self.fan.get(name, 0) + sign
        if not self.fan[name]:
            del self.fan[name], self.shape[name], self.total[name]
        self.terms.pop(name, None)

    def _lengths(self, rhs):
        longest = len(rhs) if self.longest_chunk is None else min(len(rhs), self.longest_chunk)
        return range(1 if self.single_chunks else 2, longest + 1)

    def _add(self, lhs, rhs, count):
        productions = self.rules.setdefault(lhs, {})
        if rhs in productions:
            self._count(lhs, productions[rhs], -1)
            productions[rhs] += count
        else:
            productions[rhs] = count
            self.symbols += len(rhs) + 1
            for symbol in set(rhs):
                self.uses.setdefault(symbol, set()).add((lhs, rhs))
            self.heads.setdefault(rhs, set()).add(lhs)
            for run, n in runs_in(rhs, self._lengths(rhs)).items():
                self.runs[run] += n
                if self.runs[run] > 1:
                    self.repeated.add(run)
            self._near(lhs, rhs, +1)
        self._count(lhs, productions[rhs], +1)

    def _remove(self, lhs, rhs):
        count = self.rules[lhs].pop(rhs)
        if not self.rules[lhs]:
            del self.rules[lhs]
        self._count(lhs, count, -1)
        self.symbols -= len(rhs) + 1
        for symbol in set(rhs):
            self.uses[symbol].discard((lhs, rhs))
            if not self.uses[symbol]:
                del self.uses[symbol]
        self.heads[rhs].discard(lhs)
        if not self.heads[rhs]:
            del self.heads[rhs]
        for run, n in runs_in(rhs, self._lengths(rhs)).items():
            self.runs[run] -= n
            if self.runs[run] < 2:
                self.repeated.discard(run)
            if not self.runs[run]:
                del self.runs[run]
        self._near(lhs, rhs, -1)
        return count

    def _pair(self, x, y):
        return (x, y) if self.order[x] < self.order[y] else (y, x)

    def _near(self, lhs, rhs, sign):
        """Keep count of what brings two nonterminals together: one place of difference between two
        productions of a nonterminal, the same production under both, a production that is the other."""
        def note(x, y):
            if x != y:
                pair = self._pair(x, y)
                self.near[pair] += sign
                if not self.near[pair]:
                    del self.near[pair]

        for i, symbol in enumerate(rhs):
            key = (lhs, rhs[:i] + (None,) + rhs[i + 1:])
            seen = self.holes.setdefault(key, set())
            if sign < 0:
                seen.discard(symbol)
            for other in seen:
                note(symbol, other)
            if sign > 0:
                seen.add(symbol)
            elif not seen:
                del self.holes[key]
        for other in self.heads.get(rhs, ()):
            note(lhs, other)                     # called after `heads` gained lhs, or before it lost it: not itself
        if len(rhs) == 1:
            note(lhs, rhs[0])

    def _add_word(self, lhs, terminal, count):
        words = self.words.setdefault(lhs, {})
        if terminal in words:
            self._count(lhs, words[terminal], -1)
            words[terminal] += count
        else:
            words[terminal] = count
            self.lexical += 1
            self.terminals[terminal] += 1
            self.holders.setdefault(terminal, set()).add(lhs)
        self._count(lhs, words[terminal], +1)

    def _remove_word(self, lhs, terminal):
        count = self.words[lhs].pop(terminal)
        if not self.words[lhs]:
            del self.words[lhs]
        self._count(lhs, count, -1)
        self.lexical -= 1
        self.terminals[terminal] -= 1
        if not self.terminals[terminal]:
            del self.terminals[terminal]
        self.holders[terminal].discard(lhs)
        if not self.holders[terminal]:
            del self.holders[terminal]
        return count

    def name(self, name):
        """Register a nonterminal; the order it was made in settles equal scores."""
        if name not in self.order:
            self.order[name] = len(self.order)
        return name

    def copy(self):
        other = Grammar(self.alpha0, self.weight, self.lexical_merging, self.single_chunks, self.longest_chunk,
                        self.symbol_cost, self.wide, self.lowest, self.blind_merges)
        other.rules = {lhs: dict(productions) for lhs, productions in self.rules.items()}
        other.words = {lhs: dict(words) for lhs, words in self.words.items()}
        other.order = dict(self.order)
        other.uses = {symbol: set(where) for symbol, where in self.uses.items()}
        other.heads = {rhs: set(lhs) for rhs, lhs in self.heads.items()}
        other.runs = Counter(self.runs)
        other.shape = {name: Counter(shape) for name, shape in self.shape.items()}
        other.total = Counter(self.total)
        other.fan = dict(self.fan)
        other.wide, other.lowest = self.wide, self.lowest
        other.holes = {key: set(seen) for key, seen in self.holes.items()}
        other.near = Counter(self.near)
        other.repeated = set(self.repeated)
        other.stamp = Counter(self.stamp)
        other.pooled = dict(self.pooled)
        other.holders = {terminal: set(lhs) for terminal, lhs in self.holders.items()}
        other.symbols, other.lexical, other.made = self.symbols, self.lexical, self.made
        other.terminals = Counter(self.terminals)
        other.terms = dict(self.terms)
        other.steps = list(self.steps)
        other.blind = self.blind
        return other

    def restore(self, other):
        self.__dict__.update(other.copy().__dict__)

    # -- taking a sample in -------------------------------------------------------------------
    def incorporate(self, tokens, count=1):
        """One sample: a production of the start symbol, one nonterminal for each terminal."""
        if not tokens:
            raise ValueError("an empty sample")
        rhs = []
        for token in tokens:
            name = self.word_holder(token)
            if name is None:
                name = self.name(pre(token))
            self._add_word(name, token, count)
            rhs.append(name)
        self._add(START, tuple(rhs), count)
        return tuple(rhs)

    def word_holder(self, token):
        """The nonterminal that expands to this terminal, if there is one (the oldest, if several)."""
        holders = self.holders.get(token)
        return min(holders, key=self.order.get) if holders else None

    # -- the judge ----------------------------------------------------------------------------
    def term(self, name):
        if name not in self.terms:
            self.terms[name] = evidence(self.shape.get(name, {}), self.total.get(name, 0), self.alpha0)
        return self.terms[name]

    def bits(self, symbols, names, lexical):
        """The description length of a grammar of that size."""
        cost = math.log2(names + 1) if self.symbol_cost == 'log(N+1)' else math.log2(names) + 1
        return symbols * cost + (lexical * math.log2(len(self.terminals)) if len(self.terminals) > 1 else 0.0)

    def description_length(self):
        return self.bits(self.symbols, self.size(), self.lexical)

    def log_evidence(self):
        """Bits (negative): the log probability of the counts."""
        return math.fsum(self.term(name) for name in self.names()) / LN2

    def score(self):
        """The log posterior of the structure, in bits, up to a constant."""
        return -self.weight * self.description_length() + self.log_evidence()

    # -- merge --------------------------------------------------------------------------------
    def may_merge(self, x, y):
        if x == y or not self.expansions(x) or not self.expansions(y):
            return False
        return self.lexical_merging or (x not in self.words and y not in self.words)

    def kept(self, x, y):
        """The name the merged nonterminal keeps: the start symbol's, or the older one's."""
        if START in (x, y):
            return START
        return x if self.order[x] < self.order[y] else y

    def _merged(self, x, y):
        """The productions that merging x and y changes: {lhs: {old rhs: new rhs or None}}, and z."""
        z = self.kept(x, y)
        gone = y if z == x else x
        changed = {}
        for lhs, rhs in self.uses.get(gone, ()):
            new_lhs = z if lhs == gone else lhs
            new = tuple(z if symbol == gone else symbol for symbol in rhs)
            changed.setdefault(new_lhs, {})[(lhs, rhs)] = None if new == (new_lhs,) else new
        for rhs in self.rules.get(gone, {}):
            if (gone, rhs) not in changed.get(z, {}):
                changed.setdefault(z, {})[(gone, rhs)] = None if rhs == (z,) else rhs
        # a production of z that is z -> gone becomes z -> z, caught above; z -> z cannot stand already
        return z, gone, changed

    def delta_merge(self, x, y):
        """The change in score if x and y were merged, or None when that is not a step."""
        if not self.may_merge(x, y):
            return None
        z, gone, changed = self._merged(x, y)
        symbols, terms_before, terms_after = self.symbols, [], []
        lexical = self.lexical
        for lhs in sorted(set(changed) | {z}, key=self.order.get):
            shape, total = Counter(self.shape.get(lhs, {})), self.total.get(lhs, 0)
            sources = [lhs, gone] if lhs == z else [lhs]
            if lhs == z:
                for count, many in self.shape.get(gone, {}).items():
                    shape[count] += many
                total += self.total.get(gone, 0)
                terms_before.append(self.term(gone))
            terms_before.append(self.term(lhs))
            images = {}
            for (old_lhs, old), new in changed.get(lhs, {}).items():
                count = self.rules[old_lhs][old]
                shape[count] -= 1
                if new is None:
                    total -= count
                    symbols -= len(old) + 1
                else:
                    images.setdefault(new, []).append(count)
                    symbols -= len(old) + 1
            for new, counts in images.items():
                count = sum(counts)
                for source in sources:           # a production that stays as it is and is now the same
                    if new in self.rules.get(source, {}) and (source, new) not in changed.get(lhs, {}):
                        shape[self.rules[source][new]] -= 1
                        count += self.rules[source][new]
                        symbols -= len(new) + 1
                shape[count] += 1
                symbols += len(new) + 1
            if lhs == z:
                for terminal, count in self.words.get(gone, {}).items():
                    if terminal in self.words.get(z, {}):
                        shape[count] -= 1
                        shape[self.words[z][terminal]] -= 1
                        shape[count + self.words[z][terminal]] += 1
                        lexical -= 1
            shape = {count: many for count, many in shape.items() if many}
            if lhs == z and not shape:
                return None                      # nothing would be left for the merged nonterminal to expand to
            terms_after.append(evidence(shape, total, self.alpha0))
        change = -self.weight * (self.bits(symbols, self.size() - 1, lexical) - self.description_length())
        return change + (math.fsum(terms_after) - math.fsum(terms_before)) / LN2

    def merge(self, x, y):
        if not self.may_merge(x, y):
            raise ValueError(f"not a merge: {x}, {y}")
        z, gone, changed = self._merged(x, y)
        self.blind += self._pair(x, y) not in self.near
        moved = []
        for lhs in sorted(changed, key=self.order.get):
            for (old_lhs, old), new in sorted(changed[lhs].items(), key=lambda item: self._key(item[0])):
                count = self._remove(old_lhs, old)
                if new is not None:
                    moved.append((lhs, new, count))
        for lhs, new, count in moved:
            self._add(lhs, new, count)
        for terminal in sorted(self.words.get(gone, {})):
            self._add_word(z, terminal, self._remove_word(gone, terminal))
        if not self.expansions(z):
            raise ValueError(f"merging {x} and {y} leaves nothing to expand")
        self.steps.append(('merge', x, y, z))
        return z

    def _key(self, production):
        lhs, rhs = production
        return (self.order[lhs], tuple(self.order[symbol] for symbol in rhs))

    # -- chunk --------------------------------------------------------------------------------
    def chunk_named(self, run):
        """The nonterminal whose one production is this run, if there is one."""
        found = [lhs for lhs in self.heads.get(run, ()) if lhs != START and self.expansions(lhs) == 1]
        return min(found, key=self.order.get) if found else None

    def _rewritten(self, run, name):
        """The productions that hold the run: [(lhs, old rhs, new rhs, occurrences)], the chunk's own left out."""
        out = []
        for lhs, rhs in sorted(self.uses.get(run[0], ()), key=self._key):
            if (lhs, rhs) == (name, run):
                continue
            new, n = replaced(rhs, run, name)
            if n:
                out.append((lhs, rhs, new, n))
        return out

    def delta_chunk(self, run):
        """The change in score if the run were chunked, or None when that is not a step."""
        k, name = len(run), self.chunk_named(run)
        if name is None:
            seen = self.runs.get(run, 0)
            if (k == 1 and not (self.single_chunks and seen >= 1)) or (k > 1 and seen < 2) or run == (START,):
                return None
            if k == 1 and self.heads.get(run) and all(self.expansions(lhs) == 1 for lhs in self.heads[run]) \
                    and len(self.uses.get(run[0], ())) == len(self.heads[run]):
                return None                      # it stands only as the whole of single productions: chunked already
            symbols = self.symbols - seen * (k - 1) + (k + 1)
            return -self.weight * (self.bits(symbols, self.size() + 1, self.lexical) - self.description_length())
        rewritten = self._rewritten(run, name)
        if not rewritten:
            return None
        symbols, terms_before, terms_after = self.symbols, [], []
        by_lhs = {}
        for lhs, old, new, _n in rewritten:
            by_lhs.setdefault(lhs, []).append((old, new))
        for lhs, pairs in by_lhs.items():
            shape, images = Counter(self.shape[lhs]), {}
            for old, new in pairs:
                shape[self.rules[lhs][old]] -= 1
                symbols -= len(old) + 1
                images.setdefault(new, []).append(self.rules[lhs][old])
            for new, counts in images.items():
                count = sum(counts)
                if new in self.rules[lhs]:
                    shape[self.rules[lhs][new]] -= 1
                    count += self.rules[lhs][new]
                    symbols -= len(new) + 1
                shape[count] += 1
                symbols += len(new) + 1
            terms_before.append(self.term(lhs))
            terms_after.append(evidence({c: m for c, m in shape.items() if m}, self.total[lhs], self.alpha0))
        change = -self.weight * (self.bits(symbols, self.size(), self.lexical) - self.description_length())
        return change + (math.fsum(terms_after) - math.fsum(terms_before)) / LN2

    def chunk(self, run):
        run = tuple(run)
        name = self.chunk_named(run)
        fresh = name is None
        if fresh:
            self.made += 1
            name = self.name(f"X{self.made}")
        rewritten = self._rewritten(run, name)
        if not rewritten:
            raise ValueError(f"not a chunk: {run}")
        uses, moved = 0, []
        for lhs, old, new, n in rewritten:
            count = self._remove(lhs, old)
            moved.append((lhs, new, count))
            uses += n * count
        for lhs, new, count in moved:
            self._add(lhs, new, count)
        self._add(name, run, uses)
        self.steps.append(('chunk', run, name))
        return name

    # -- the search ---------------------------------------------------------------------------
    def merges(self):
        """Every pair that may be merged, older first."""
        names = sorted(self.names(), key=self.order.get)
        if not self.lexical_merging:
            names = [name for name in names if name not in self.words]
        if not self.blind_merges:
            return sorted((pair for pair in self.near if self.may_merge(*pair)), key=lambda pair: (self.order[pair[0]], self.order[pair[1]]))
        return [(x, y) for i, x in enumerate(names) for y in names[i + 1:]]

    def candidates(self):
        """Every step that may be taken: (change in score, 'merge' or 'chunk', what)."""
        out = []
        for x, y in self.merges():
            change = self.delta_merge(x, y)
            if change is not None:
                out.append((change, 'merge', (x, y)))
        for run in self.runs:
            change = self.delta_chunk(run)
            if change is not None:
                out.append((change, 'chunk', run))
        return out

    def rank(self, candidate):
        change, kind, what = candidate
        return (-round(change, CLOSE), kind, tuple(self.order[symbol] for symbol in what))

    def best_chunk(self):
        """The best chunk. A new chunk changes nothing but the number of symbols, so the best is the one
        that saves most; a run that is a chunk already is worked out in full."""
        found, saved = [], None
        runs = self.runs if self.single_chunks else self.repeated
        for run in runs:
            if self.heads.get(run) and self.chunk_named(run) is not None:
                change = self.delta_chunk(run)
                if change is not None:
                    found.append((change, 'chunk', run))
                continue
            saving = self.runs[run] * (len(run) - 1) - (len(run) + 1)
            if saved is None or saving >= saved[0]:
                key = (-saving, tuple(self.order[symbol] for symbol in run))
                if saved is None or key < saved[1]:
                    saved = (saving, key, run)
        if saved is not None:
            change = self.delta_chunk(saved[2])
            if change is not None:
                found.append((change, 'chunk', saved[2]))
            else:                                # the run that saves most is not a step: fall back on all of them
                return min((c for c in self.candidates() if c[1] == 'chunk'), key=self.rank, default=None)
        return min(found, key=self.rank) if found else None

    def pool(self, x, y):
        """The change in evidence (nats) when x and y become one and nothing else changes."""
        pair = self._pair(x, y)
        stamps = (self.stamp[x], self.stamp[y])
        held = self.pooled.get(pair)
        if held is None or held[0] != stamps:
            shape = Counter(self.shape[x])
            shape.update(self.shape[y])
            value = evidence(shape, self.total[x] + self.total[y], self.alpha0) - self.term(x) - self.term(y)
            held = self.pooled[pair] = (stamps, value)
        return held[1]

    def wide_merges(self):
        """The merges tried in a large grammar: see `wide`."""
        out, tried = [], set()
        for pair in self.near:
            change = self.delta_merge(*pair)
            tried.add(pair)
            if change is not None:
                out.append((change, 'merge', pair))
        if not self.blind_merges:
            return out
        gain = -self.weight * (self.bits(self.symbols, self.size() - 1, self.lexical) - self.description_length())
        names = self.names()
        single = sorted((name for name in names if self.fan[name] == 1), key=lambda name: (self.total[name], self.order[name]))
        several = [name for name in names if self.fan[name] > 1]
        low = single[:self.lowest]
        pairs = [self._pair(x, y) for i, x in enumerate(low) for y in low[i + 1:]]
        for name in several:
            for other in low:
                if self._pair(name, other) not in tried:
                    pairs.append(self._pair(name, other))
                    break
        pairs += [self._pair(x, y) for i, x in enumerate(several) for y in several[i + 1:]]
        for pair in pairs:
            if pair not in tried and self.may_merge(*pair):
                tried.add(pair)
                out.append((gain + self.pool(*pair) / LN2, 'merge', pair))
        return out

    def best(self):
        if not self.wide:
            found = self.candidates()
            return min(found, key=self.rank) if found else None
        found = self.wide_merges()
        chunk = self.best_chunk()
        if chunk is not None:
            found.append(chunk)
        return min(found, key=self.rank) if found else None

    def take(self, candidate):
        _change, kind, what = candidate
        return self.merge(*what) if kind == 'merge' else self.chunk(what)

    def climb(self, lookahead=1, most=None):
        """Best first. Returns the number of steps kept."""
        kept = len(self.steps)
        while most is None or len(self.steps) - kept < most:
            step = self.best()
            if step is None:
                break
            if step[0] > 10 ** -CLOSE:
                self.take(step)
                continue
            if lookahead < 2:
                break
            height, base = self.score(), self.copy()         # a best so far: look ahead from it
            for _ in range(lookahead):
                self.take(step)                              # the best step there is, though it gains nothing
                if self.score() > height + 10 ** -CLOSE:
                    break
                step = self.best()
                if step is None:
                    break
            if self.score() > height + 10 ** -CLOSE:
                continue
            self.restore(base)
            break
        return len(self.steps) - kept

    def climb_levels(self, lookahead=2):
        """The two-level best-first search (4.3.5): merge as far as merging goes, then take the best
        chunk and merge again, and so on. Stops when `lookahead` chunks in a row, each followed by
        its merges, have not brought a new best, and goes back to the best."""
        def merging():
            height, base, misses = self.score(), None, 0
            while True:
                found = [c for c in self.candidates() if c[1] == 'merge']
                if not found:
                    break
                step = min(found, key=self.rank)
                if base is None and step[0] <= 10 ** -CLOSE:
                    if lookahead < 2:
                        break
                    base = self.copy()
                self.take(step)
                if self.score() > height + 10 ** -CLOSE:
                    height, base, misses = self.score(), None, 0
                else:
                    misses += 1
                    if misses >= lookahead:
                        break
            if base is not None:
                self.restore(base)

        kept = len(self.steps)
        merging()
        height, base, misses = self.score(), self.copy(), 0
        while True:
            found = [c for c in self.candidates() if c[1] == 'chunk']
            if not found:
                break
            self.take(min(found, key=self.rank))
            merging()
            if self.score() > height + 10 ** -CLOSE:
                height, base, misses = self.score(), self.copy(), 0
            else:
                misses += 1
                if misses >= lookahead:
                    break
        self.restore(base)
        return len(self.steps) - kept

    # -- reading it ---------------------------------------------------------------------------
    def productions(self):
        """[(lhs, rhs, count)], lexical ones with the terminal as a one-string rhs marked by `"`."""
        out = [(lhs, rhs, count) for lhs, productions in self.rules.items() for rhs, count in productions.items()]
        out += [(lhs, (f'"{terminal}"',), count) for lhs, words in self.words.items() for terminal, count in words.items()]
        return sorted(out, key=lambda p: (self.order[p[0]], -p[2], p[1]))

    def signature(self, counts=False):
        """The grammar's structure with the names of nonterminals left out: equal for two grammars that
        differ only in what their nonterminals are called (and, without `counts`, in their counts)."""
        names = self.names()
        colour = {name: int(name == START) for name in names}
        for _ in range(len(names) + 1):
            keys = {}
            for name in names:
                right = sorted((tuple(colour[s] for s in rhs), count if counts else 0)
                               for rhs, count in self.rules.get(name, {}).items())
                words = sorted((terminal, count if counts else 0) for terminal, count in self.words.get(name, {}).items())
                used = sorted((colour[lhs], tuple(-1 if s == name else colour[s] for s in rhs))
                              for lhs, rhs in self.uses.get(name, ()))
                keys[name] = repr((colour[name], right, words, used))
            ranks = {key: rank for rank, key in enumerate(sorted(set(keys.values())))}
            new = {name: ranks[keys[name]] for name in names}
            settled = len(set(new.values())) == len(set(colour.values()))
            colour = new
            if settled:
                break
        return tuple(sorted(
            [repr((colour[lhs], tuple(colour[s] for s in rhs), count if counts else 0))
             for lhs, productions in self.rules.items() for rhs, count in productions.items()]
            + [repr((colour[lhs], terminal, count if counts else 0))
               for lhs, words in self.words.items() for terminal, count in words.items()]))

    def show(self):
        lines = []
        for lhs in sorted(self.names(), key=self.order.get):
            right = [f"{' '.join(rhs)} ({count})" for rhs, count in sorted(self.rules.get(lhs, {}).items(), key=lambda p: (-p[1], p[0]))]
            right += [f'"{terminal}" ({count})' for terminal, count in sorted(self.words.get(lhs, {}).items(), key=lambda p: (-p[1], p[0]))]
            lines.append(f"{lhs} -> {' | '.join(right)}")
        return '\n'.join(lines)


def grammar_of(samples, **settings):
    """The grammar that holds every sample as its own production. `samples`: [(tokens, count)]."""
    grammar = Grammar(**settings)
    for tokens, count in samples:
        grammar.incorporate(list(tokens), count)
    return grammar


def written(productions, **settings):
    """A grammar written out by hand, for comparing: {lhs: [rhs, ...]}, a rhs a list of nonterminals or one
    quoted terminal ('"a"'). Counts are 1."""
    grammar = Grammar(**settings)
    for lhs, rights in productions.items():
        grammar.name(lhs)
    for lhs, rights in productions.items():
        for rhs in rights:
            if len(rhs) == 1 and rhs[0].startswith('"'):
                grammar._add_word(lhs, rhs[0].strip('"'), 1)
            else:
                for symbol in rhs:
                    grammar.name(symbol)
                grammar._add(lhs, tuple(rhs), 1)
    return grammar


# -- beam search ------------------------------------------------------------------------------
def beam(grammar, width=3, depth=None):
    """Beam search (4.3.5). The beam holds grammars, best first; `width` is the most that are waiting to
    be extended and `depth` the most held in all. One round extends every waiting grammar by every
    step. It ends when none is waiting. Returns the best grammar met."""
    depth = depth or 2 * width
    nodes = [[grammar.score(), 0, grammar.copy(), False]]          # score, age, grammar, extended
    seen = {grammar.signature(counts=True)}
    made = 1
    while any(not node[3] for node in nodes):
        waiting = [node for node in nodes if not node[3]]
        for node in waiting:
            node[3] = True
            for candidate in sorted(node[2].candidates(), key=node[2].rank):
                child = node[2].copy()
                child.take(candidate)
                mark = child.signature(counts=True)
                if mark in seen:
                    continue
                seen.add(mark)
                nodes.append([child.score(), made, child, False])
                made += 1
        nodes.sort(key=lambda node: (-round(node[0], CLOSE), node[1]))
        open_kept = 0
        for node in nodes:
            if not node[3]:
                open_kept += 1
                if open_kept > width:
                    node[3] = None                                 # cut
        nodes = [node for node in nodes if node[3] is not None][:depth]
    return nodes[0][2]
