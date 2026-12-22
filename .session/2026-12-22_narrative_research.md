# Research memo — narrative coaching prompt (2026-12-22)

Scope: research inputs for preparing gold-set narratives. No production prompt
or validator was changed by this memo. Sources fetched on 2026-12-22; search
snippets are marked where the publisher page could not be fetched.

## 1. Chess expertise and learning

- **Chase & Simon (1973), Perception in Chess** — masters recognize structured
  board chunks; random positions erase the advantage. Implication: a coaching
  narrative should name a recognizable cue/pattern, not recite engine lines.
  https://matt.colorado.edu/teaching/highcog/fall8/cs73.pdf
- **Gobet & Simon (1998), Expert Chess Memory: Revisiting the Chunking
  Hypothesis** — chunks/templates are long-term retrieval structures; skill
  is pattern recognition plus search. Implication: one transferable cue is
  worth more than many unrelated facts.
  https://doi.org/10.1080/741942359
- **Ericsson et al. deliberate practice in chess** — serious study, feedback,
  repetition and correction matter; the 2026 large Chess.com cohort study
  reports deliberate-practice-aligned activities (reviews, lessons, puzzles)
  at a substantial efficiency advantage over raw gameplay (search excerpt;
  full publisher page not fetched).
  https://doi.org/10.1002/acp.1106
  https://doi.org/10.1177/09567976261452568
- **Dan Heisman — Principles: Improving and Learning** — improvement comes
  from learning a pattern/principle or identifying and avoiding a repeated
  mistake, not from winning games; practice until you do not get it wrong.
  Implication: one concrete habit + a repeatable drill with an immediate
  correctness check; never “play more games” as the only advice.
  https://danheisman.com/improvelearn.html

## 2. Feedback and instructional design

- **Hattie & Timperley (2007), The Power of Feedback** — effective feedback
  answers Where am I going?, How am I doing?, Where to next? at task,
  process and self-regulation levels; person-level praise is weak.
  https://doi.org/10.3102/003465430298487
  Fetch summary: TU Delft, Provide effective feedback:
  https://www.tudelft.nl/en/teaching-support/educational-advice/teach/provide-effective-feedback
  Implication: the four sections are not decoration. “Co se povedlo” names an
  observable decision, not a personality trait; “Do další hry” gives a
  self-monitoring cue and a next action.
- **Cognitive load / worked examples** — novices learn new procedures better
  from focused worked examples with self-explanation than from unfocused
  trial-and-error; cut inessential information and fade support as skill
  grows. MIT Teaching + Learning Lab:
  https://tll.mit.edu/teaching-resources/how-people-learn/worked-examples
  Paas & van Merriënboer (2020):
  https://doi.org/10.1177/0963721420922183
  Implication: one main mechanism, at most two concrete moves in the key
  moment, no extra board squares/motifs/engine lines that are not in the facts.

## 3. Grounded chess commentary and factuality

- **ACT-Eval (2026), Hallucinations on the Board** — decomposes chess
  commentary into atomic claims and verifies them with engine/board tools and
  expert gold atoms; factual precision and conceptual coverage are distinct;
  fluent commentary can still contain many wrong sub-claims.
  https://arxiv.org/html/2608.04240
  Implication: every concrete move/number/phase claim needs evidence ids; a
  fluent mechanism is not evidence of faithful reasoning.
- **CCC / GCC-Eval (Kim et al., NAACL 2025), Bridging the Gap between Expert
  and Language Models** — concept-guided commentary prioritizes expert
  concepts; evaluation must distinguish informativness from fluency.
  https://aclanthology.org/2025.naacl-long.481/
  Implication: keep the fact pack prioritized around the main concept and
  label pattern/motif as hypotheses.
- **Doc Chess Explanations Reflect Model Decisions? (BlackboxNLP 2026)** —
  linguistic plausibility, consistency with an action and solution
  correctness are different properties; plausible explanations can be
  unfaithful (search result; publisher page not fetched).
  https://aclanthology.org/2026.blackboxnlp-1.21.pdf
- **FActScore (Min et al., 2023)** and attribution work (AIS) — break long
  generation into atomic facts and measure support against a reliable source;
  attribution is a separate evaluation axis.
  https://aclanthology.org/2023.emnlp-main.741/
  https://doi.org/10.1162/coli_a_00490

## 4. Design decisions for gold-set narrative preparation

1. Keep the existing four headings and hard fact constraints.
2. Add a research-informed addendum (`gold-v1`) rather than silently changing
   the production prompt:
   - one main mechanism; max two concrete moves in the key moment;
   - observable behaviour/decision in “Co se povedlo”, no person-level praise;
   - one cue + one repeatable 10-minute drill with immediate check;
   - every concrete claim must be directly in the fact pack; no new squares,
     threats, motifs, numbers or causal claims;
   - engine PV is a hypothetical branch, never the played game;
   - pattern/motif is a hypothesis, and missing mechanism is admitted once.
3. Prepare per-candidate request bundles from the approved 16 reference
   vectors; keep source report/cache untouched.
4. Generate/evaluate only through explicit provider path; the offline harness
   audits atomic claims and keeps the human rubric separate.
5. Do not treat research snippets as product-quality proof; they are design
   and evaluation rationale, not a guarantee of model truth.
