# Can one learner teach another a quantitative rule?

A successful transfer must save work after paying for the donor, keep held-out accuracy, and reject incompatible advice. The previous text studies changed the vocabulary by hand across domains. Here a single quantitative learner must pick a rule and send it to another instance without a person choosing the formula. Each instance starts fresh. The experimenter still chooses the family, the input order and who communicates.

## Generate after freezing the method

Publish the learner and a separately authored generator before scoring. Use the **first public commit containing both files** as the literal lowercase 40-character seed for `tools.hidden_worlds.worlds`. No reseeding, model edits or selection of favorable episodes. The generator author knew the permitted power family but did not inspect the learner. Neither contributor is an independent external evaluator.

Run all 64 episodes. Each contains one source, a recipient with matching powers but a fresh scale and a recipient with different powers and scale. Each role gets 24 positive examples with two inputs. Fit on the first eight, validate on the next eight and predict the last eight before looking at their answers. No role name, generating formula, target for a query, seed or episode number goes to the learner. No state passes between episodes. The 32 source laws recur twice and are drawn separately from the 32 mismatched laws. Draws are rounded to nine significant digits. These constructed cases favor this family.

## Identical search with and without advice

Search `y = c × product(x[j] ** (k[j]/2))`, with k in the integers from −6 through 6, excluding the all-zero tuple. Search by increasing sum of absolute k, then lexicographic order. Fit log(c) by averaging training log residuals. Stop at the first candidate whose maximum absolute natural log error across fitting and validation is at most 0.000001. Abstain if none passes. Do not use the final eight to select or refit.

Send only a version number and the ordered integer exponents in JSON. No scale, observations, fitted values or executable code may pass. A recipient tests this candidate first with its own scale. If rejected, resume the same search, skipping the already tested tuple. Run each recipient again without advice. Count one probe per tested tuple including failed transfers. Compare total probes for donor plus two assisted recipients with donor plus two unaided recipients. Count the donor once in each scenario. A probe count measures search effort and says nothing about elapsed time, energy or network cost.

**One joint decision.** Require 64 validated donors with all 512 held-out answers correct, 64 matching rules reused, all 64 incompatible rules rejected, and all 1,024 recipient predictions correct in both modes at the same log tolerance. Require at least a 20% total reduction in probes. Publish the full episode table including extra probes from incompatible transfers and all failures. No claim about autonomous science, noisy data, causal mechanisms or general intelligence follows from this test.
