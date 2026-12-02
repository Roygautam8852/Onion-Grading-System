// Regulatory grading logic aligned with GRADING_RULES.md & src/grading/grading_rules.json

export const DEFAULT_GRADING_RULES = {
  rule_version: 'v1.2.0-2026',
  standard_authority: 'ICAR-DOGR / Ministry of Consumer Affairs',
  confidence_review_threshold: 0.70,
  size_thresholds_mm: {
    grade_a_min_diameter: 45.0,
    grade_b_min_diameter: 35.0,
    undersized_max_diameter: 35.0,
  },
  tolerances: {
    max_allowed_urs_pct_for_acceptance: 10.0,
    max_allowed_urs_pct_for_conditional: 20.0,
  },
  defect_severity_mapping: {
    Healthy: 'PASS',
    Damaged: 'REJECT',
    Rotten: 'REJECT',
    Sprouted: 'REJECT',
  },
};

export const MANDI_OPTIONS = [
  { id: 'LSG', name: 'Lasalgaon APMC, Nashik (MH)', code: 'MH-LSG-01' },
  { id: 'PMP', name: 'Pimpalgaon Baswant APMC (MH)', code: 'MH-PMP-02' },
  { id: 'MHU', name: 'Mahuva APMC, Bhavnagar (GJ)', code: 'GJ-MHU-04' },
  { id: 'IND', name: 'Devi Ahilya Bai Holkar Mandi, Indore (MP)', code: 'MP-IND-03' },
  { id: 'AZD', name: 'Azadpur Agricultural Market (DL)', code: 'DL-AZD-01' },
  { id: 'BGL', name: 'Yeshwanthpur APMC, Bengaluru (KA)', code: 'KA-BLR-05' },
];

export const CONDITION_CLASSES = ['Healthy', 'Damaged', 'Rotten', 'Sprouted'];

/**
 * Evaluates a single onion bulb against the active grading rules.
 */
export function evaluateBulbGrade(bulb, rules = DEFAULT_GRADING_RULES) {
  const effectiveCondition = bulb.inspector_override || bulb.condition_class;
  const diameter = Number(bulb.diameter_mm || 0);
  const severity = rules.defect_severity_mapping[effectiveCondition] || 'REJECT';

  if (severity !== 'PASS' || diameter < rules.size_thresholds_mm.grade_b_min_diameter) {
    return 'URS';
  }
  if (diameter >= rules.size_thresholds_mm.grade_a_min_diameter) {
    return 'Grade A';
  }
  return 'Grade B';
}

/**
 * Recalculates all lot-level statistics, percentages, defect counts, and verdict
 * dynamically whenever bulbs are loaded or an inspector overrides a prediction.
 */
export function recalculateInspectionLot(inspection, rules = DEFAULT_GRADING_RULES) {
  const updatedBulbs = (inspection.bulbs || []).map((bulb) => {
    const grade = evaluateBulbGrade(bulb, rules);
    const isFlagged =
      bulb.confidence < (rules.confidence_review_threshold ?? 0.70) &&
      !bulb.review_resolved;

    return {
      ...bulb,
      effective_condition: bulb.inspector_override || bulb.condition_class,
      grade,
      is_flagged_for_review: bulb.confidence < (rules.confidence_review_threshold ?? 0.70),
      needs_action: isFlagged,
    };
  });

  const total = updatedBulbs.length;
  let gradeACount = 0;
  let gradeBCount = 0;
  let ursCount = 0;
  let diameterSum = 0;

  const defectBreakdown = {
    Healthy: 0,
    Damaged: 0,
    Rotten: 0,
    Sprouted: 0,
  };

  for (const b of updatedBulbs) {
    if (b.grade === 'Grade A') gradeACount += 1;
    else if (b.grade === 'Grade B') gradeBCount += 1;
    else ursCount += 1;

    const cond = b.effective_condition;
    if (defectBreakdown[cond] !== undefined) {
      defectBreakdown[cond] += 1;
    }
    diameterSum += Number(b.diameter_mm || 0);
  }

  const gradeAPct = total > 0 ? Number(((gradeACount / total) * 100).toFixed(1)) : 0;
  const gradeBPct = total > 0 ? Number(((gradeBCount / total) * 100).toFixed(1)) : 0;
  const ursPct = total > 0 ? Number(((ursCount / total) * 100).toFixed(1)) : 0;
  const avgDiameter = total > 0 ? Number((diameterSum / total).toFixed(1)) : 0;

  let lotVerdict = 'ACCEPTED';
  if (ursPct > rules.tolerances.max_allowed_urs_pct_for_conditional) {
    lotVerdict = 'REJECTED';
  } else if (ursPct > rules.tolerances.max_allowed_urs_pct_for_acceptance) {
    lotVerdict = 'CONDITIONAL';
  }

  const flaggedCount = updatedBulbs.filter((b) => b.is_flagged_for_review).length;
  const pendingReviewCount = updatedBulbs.filter((b) => b.is_flagged_for_review && !b.review_resolved).length;

  return {
    ...inspection,
    bulbs: updatedBulbs,
    total_bulbs: total,
    grade_a_count: gradeACount,
    grade_b_count: gradeBCount,
    urs_count: ursCount,
    grade_a_percentage: gradeAPct,
    grade_b_percentage: gradeBPct,
    urs_percentage: ursPct,
    avg_diameter_mm: avgDiameter,
    lot_verdict: lotVerdict,
    defect_breakdown: defectBreakdown,
    flagged_count: flaggedCount,
    pending_review_count: pendingReviewCount,
  };
}
