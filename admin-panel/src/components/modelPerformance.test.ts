import { describe, expect, it } from 'vitest';

import { modelLines, tryOnLines } from './ModelPerformance';

describe('model performance (SFR-041)', () => {
  it('shows the live models measured quality', () => {
    const lines = modelLines({
      recommendation: { live_model: { metrics: { ndcg10_lightgbm: 0.9931, ndcg10_rules_only: 0.945, validator_accuracy: 0.9664 } } },
      scoring: { live_model: { metrics: { valid_mae: 2.72, valid_r2: 0.9114 } }, weights: { style: 0.25, fit: 0.25 } },
    });
    expect(lines.recommendation[0][1]).toBe('0.993 vs 0.945 rules only');
    expect(lines.recommendation[1][1]).toBe('96.6%');
    expect(lines.look[0][1]).toBe('2.72');
    expect(lines.look[2][1]).toBe('style 0.25 · fit 0.25');
  });

  it('shows dashes when a number is missing', () => {
    const lines = modelLines({});
    expect(lines.recommendation.every(([, v]) => v.includes('—'))).toBe(true);
    expect(lines.look[2][1]).toBe('—');
  });

  it('summarises what shoppers said about their try-ons', () => {
    const lines = tryOnLines({
      ratings: 12, average: 3.6667, problems: { face: 1, background: 4, blurry: 0 },
      consented: 5, ready_for_training: 3, hard_cases: 2,
    });
    expect(lines[0][1]).toBe('12, average 3.67 / 5');
    expect(lines[1][1]).toBe('picture broken 4 · face changed 1');
    expect(lines[2][1]).toBe('5 (3 good enough to train on, 2 hard cases)');
    expect(tryOnLines({ ratings: 0 })[0][1]).toBe('none yet');
    expect(tryOnLines({ up: false })).toEqual([]);
  });
});
