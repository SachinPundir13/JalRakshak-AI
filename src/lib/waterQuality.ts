/**
 * Rule-based drinking-water check against IS 10500:2012 (BIS, Second Revision,
 * including Amendment No. 2, Sept 2018).
 *
 * Limits come from the standard's Tables 1-3 (physical, general chemical, toxic) and Table 6
 * (bacteriological). Each parameter has:
 *   - an ACCEPTABLE limit  (recommended; values above make the water "not suitable"), and
 *   - a PERMISSIBLE limit in the absence of an alternate source (above it the source
 *     must be rejected). Some parameters have "no relaxation".
 *
 * This is a screening tool, not a laboratory certificate. Pesticides, radioactive
 * substances, viruses and many other parameters are NOT covered here.
 *
 * Save as: lib/waterQuality.ts
 */

export type Lang = "en" | "hi";
export type Status = "ok" | "caution" | "fail";
export type Verdict = "suitable" | "tolerable" | "unsuitable" | "no_data";
export type EcoliState = "not_tested" | "not_detected" | "detected";

export type ParamId =
  | "ph"
  | "turbidity"
  | "tds"
  | "chlorine"
  | "fluoride"
  | "arsenic"
  | "nitrate"
  | "iron"
  | "hardness"
  | "chloride"
  | "lead";

export interface Text {
  en: string;
  hi: string;
}

export interface ParamSpec {
  id: ParamId;
  label: Text;
  unit: string;
  unitSpeech: Text;
  /** max: value must stay below a limit. range: between two bounds. residual: chlorine rule. */
  rule: "max" | "range" | "residual";
  /** max: acceptable maximum. range/residual: lower bound. */
  acceptable: number;
  /** range/residual: upper bound. */
  upper?: number;
  /** max: permissible maximum, or null when the standard says "no relaxation". */
  permissible: number | null;
  validMin: number;
  validMax: number;
  hint: Text;
}

const MGL: Text = { en: "milligrams per litre", hi: "मिलीग्राम प्रति लीटर" };

/** IS 10500:2012 limits. Source: BIS standard text, Tables 1, 2 and 3. */
export const PARAMS: ParamSpec[] = [
  {
    id: "ph",
    label: { en: "pH", hi: "पीएच" },
    unit: "",
    unitSpeech: { en: "", hi: "" },
    rule: "range",
    acceptable: 6.5,
    upper: 8.5,
    permissible: null,
    validMin: 0,
    validMax: 14,
    hint: {
      en: "Water that is too acidic or too alkaline can corrode pipes and change the taste. Have it re-tested and treated.",
      hi: "बहुत अम्लीय या क्षारीय पानी पाइपों को नुकसान पहुँचा सकता है और स्वाद बदल सकता है। दोबारा जाँच कराकर उपचार करें।",
    },
  },
  {
    id: "turbidity",
    label: { en: "Turbidity", hi: "गँदलापन (टर्बिडिटी)" },
    unit: "NTU",
    unitSpeech: { en: "N T U", hi: "एन टी यू" },
    rule: "max",
    acceptable: 1,
    permissible: 5,
    validMin: 0,
    validMax: 1000000,
    hint: {
      en: "Cloudy water can hide germs. Filter and disinfect it, or use another source until it clears.",
      hi: "गँदला पानी कीटाणुओं को छिपा सकता है। इसे छानें और कीटाणुरहित करें, या साफ़ होने तक दूसरा स्रोत इस्तेमाल करें।",
    },
  },
  {
    id: "tds",
    label: { en: "Total dissolved solids (TDS)", hi: "कुल घुलित ठोस (टीडीएस)" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 500,
    permissible: 2000,
    validMin: 0,
    validMax: 1000000,
    hint: {
      en: "A high dissolved-solids level makes water taste salty or heavy. Above the permissible limit, use another source or suitable treatment.",
      hi: "अधिक घुलित ठोस से पानी खारा या भारी लगता है। अनुमेय सीमा से ऊपर हो तो दूसरा स्रोत या उपयुक्त शोधन अपनाएँ।",
    },
  },
  {
    id: "chlorine",
    label: { en: "Free residual chlorine", hi: "अवशिष्ट क्लोरीन" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "residual",
    acceptable: 0.2,
    upper: 1,
    permissible: null,
    validMin: 0,
    validMax: 100,
    hint: {
      en: "Please tell the water supply operator so the chlorine dosing can be checked.",
      hi: "कृपया जल आपूर्ति संचालक को बताएँ ताकि क्लोरीन की मात्रा की जाँच हो सके।",
    },
  },
  {
    id: "fluoride",
    label: { en: "Fluoride", hi: "फ्लोराइड" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 1,
    permissible: 1.5,
    validMin: 0,
    validMax: 1000,
    hint: {
      en: "Long-term high fluoride can harm teeth and bones. Use another source or fluoride removal for drinking and cooking.",
      hi: "लंबे समय तक अधिक फ्लोराइड दाँतों और हड्डियों को नुकसान पहुँचा सकता है। पीने और खाना बनाने के लिए दूसरा स्रोत या फ्लोराइड-निष्कासन अपनाएँ।",
    },
  },
  {
    id: "arsenic",
    label: { en: "Arsenic", hi: "आर्सेनिक" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 0.01,
    permissible: 0.05,
    validMin: 0,
    validMax: 100,
    hint: {
      en: "Long-term arsenic exposure is seriously harmful. Do not drink this water and report it to the water authority urgently.",
      hi: "लंबे समय तक आर्सेनिक के संपर्क से गंभीर नुकसान हो सकता है। इस पानी को न पिएँ और तुरंत जल विभाग को बताएँ।",
    },
  },
  {
    id: "nitrate",
    label: { en: "Nitrate", hi: "नाइट्रेट" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 45,
    permissible: null,
    validMin: 0,
    validMax: 100000,
    hint: {
      en: "High nitrate is especially risky for infants. Do not use this water to prepare infant feeding.",
      hi: "अधिक नाइट्रेट शिशुओं के लिए विशेष रूप से खतरनाक है। शिशु का आहार बनाने में इस पानी का उपयोग न करें।",
    },
  },
  {
    id: "iron",
    label: { en: "Iron", hi: "आयरन (लोहा)" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 0.3,
    permissible: null,
    validMin: 0,
    validMax: 1000,
    hint: {
      en: "High iron causes a metallic taste and stains. Aeration and filtration usually help.",
      hi: "अधिक आयरन से पानी का स्वाद धात्विक हो जाता है और दाग पड़ते हैं। वायु-संपर्क और फ़िल्टर से आमतौर पर मदद मिलती है।",
    },
  },
  {
    id: "hardness",
    label: { en: "Total hardness", hi: "कुल कठोरता" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 200,
    permissible: 600,
    validMin: 0,
    validMax: 100000,
    hint: {
      en: "Hard water leaves scale in pipes and vessels and can change the taste.",
      hi: "कठोर पानी से पाइपों और बर्तनों में परत जमती है और स्वाद बदल सकता है।",
    },
  },
  {
    id: "chloride",
    label: { en: "Chloride", hi: "क्लोराइड" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 250,
    permissible: 1000,
    validMin: 0,
    validMax: 100000,
    hint: {
      en: "High chloride makes water taste salty and corrodes metals.",
      hi: "अधिक क्लोराइड से पानी खारा लगता है और धातुएँ जंग खाती हैं।",
    },
  },
  {
    id: "lead",
    label: { en: "Lead", hi: "सीसा (लेड)" },
    unit: "mg/L",
    unitSpeech: MGL,
    rule: "max",
    acceptable: 0.01,
    permissible: null,
    validMin: 0,
    validMax: 100,
    hint: {
      en: "Lead is toxic, especially for children. Do not drink this water and report it to the water authority urgently.",
      hi: "सीसा विषैला है, खासकर बच्चों के लिए। इस पानी को न पिएँ और तुरंत जल विभाग को बताएँ।",
    },
  },
];

export const ECOLI_HINT: Text = {
  en: "Boil the water or disinfect it with chlorine before drinking, and report it to the water authority.",
  hi: "पीने से पहले पानी को उबालें या क्लोरीन से कीटाणुरहित करें, और जल विभाग को बताएँ।",
};

export const VERDICT_TITLE: Record<Verdict, Text> = {
  suitable: { en: "Within acceptable limits", hi: "स्वीकार्य सीमा के भीतर" },
  tolerable: {
    en: "Above acceptable limits (use only if no alternative source)",
    hi: "स्वीकार्य सीमा से ऊपर (विकल्प न हो तभी उपयोग करें)",
  },
  unsuitable: { en: "Not suitable for drinking", hi: "पीने के लिए उपयुक्त नहीं" },
  no_data: { en: "Enter at least one value", hi: "कम से कम एक मान दर्ज करें" },
};

// ---------------------------------------------------------------- evaluation
export interface Measurements {
  values: Partial<Record<ParamId, number>>;
  ecoli?: EcoliState;
}

export interface ParamResult {
  id: ParamId;
  label: Text;
  unit: string;
  unitSpeech: Text;
  value: number;
  status: Status;
  acceptableText: string;
  permissibleText: string;
  reason: Text;
  hint: Text;
}

export interface InvalidEntry {
  id: ParamId;
  message: string;
}

export interface WaterReport {
  results: ParamResult[];
  invalid: InvalidEntry[];
  ecoli: EcoliState;
  verdict: Verdict;
  counts: { ok: number; caution: number; fail: number };
}

export function fmt(n: number): string {
  return Number(n.toFixed(4)).toString();
}

function acceptableText(s: ParamSpec): string {
  if (s.rule === "max") return `≤ ${fmt(s.acceptable)}`;
  if (s.rule === "residual") return `≥ ${fmt(s.acceptable)}`;
  return `${fmt(s.acceptable)} – ${fmt(s.upper as number)}`;
}

function permissibleText(s: ParamSpec): string {
  if (s.rule === "range") return "No relaxation";
  if (s.rule === "residual") return `≤ ${fmt(s.upper as number)}`;
  return s.permissible === null ? "No relaxation" : `≤ ${fmt(s.permissible)}`;
}

function judge(s: ParamSpec, v: number): { status: Status; reason: Text } {
  const f = fmt;

  if (s.rule === "range") {
    const lo = s.acceptable;
    const hi = s.upper as number;
    if (v >= lo && v <= hi) {
      return { status: "ok", reason: { en: "within the acceptable range", hi: "स्वीकार्य सीमा के भीतर" } };
    }
    return {
      status: "fail",
      reason: {
        en: `outside the allowed range of ${f(lo)} to ${f(hi)}, and the standard allows no relaxation`,
        hi: `${f(lo)} से ${f(hi)} की सीमा से बाहर है, और मानक में कोई छूट नहीं है`,
      },
    };
  }

  if (s.rule === "residual") {
    const lo = s.acceptable;
    const hi = s.upper as number;
    if (v < lo) {
      return {
        status: "caution",
        reason: {
          en: `below the minimum of ${f(lo)}, so disinfection may be insufficient`,
          hi: `न्यूनतम ${f(lo)} से कम है, इसलिए कीटाणु-शोधन अपर्याप्त हो सकता है`,
        },
      };
    }
    if (v > hi) {
      return {
        status: "fail",
        reason: {
          en: `above the permissible limit of ${f(hi)}; the source should be rejected under the standard`,
          hi: `अनुमेय सीमा ${f(hi)} से अधिक है; मानक के अनुसार स्रोत अस्वीकार किया जाना चाहिए`,
        },
      };
    }
    return { status: "ok", reason: { en: "within the acceptable range", hi: "स्वीकार्य सीमा के भीतर" } };
  }

  // rule === "max"
  if (v <= s.acceptable) {
    return { status: "ok", reason: { en: "within the acceptable limit", hi: "स्वीकार्य सीमा के भीतर" } };
  }
  if (s.permissible !== null && v <= s.permissible) {
    return {
      status: "caution",
      reason: {
        en: `above the acceptable limit of ${f(s.acceptable)} but within the permissible limit of ${f(s.permissible)}`,
        hi: `स्वीकार्य सीमा ${f(s.acceptable)} से अधिक, पर अनुमेय सीमा ${f(s.permissible)} के भीतर है`,
      },
    };
  }
  if (s.permissible !== null) {
    return {
      status: "fail",
      reason: {
        en: `above the permissible limit of ${f(s.permissible)}`,
        hi: `अनुमेय सीमा ${f(s.permissible)} से अधिक है`,
      },
    };
  }
  return {
    status: "fail",
    reason: {
      en: `above the maximum of ${f(s.acceptable)}, and the standard allows no relaxation`,
      hi: `अधिकतम ${f(s.acceptable)} से अधिक है, और मानक में कोई छूट नहीं है`,
    },
  };
}

export function evaluate(input: Measurements): WaterReport {
  const results: ParamResult[] = [];
  const invalid: InvalidEntry[] = [];

  for (const s of PARAMS) {
    const v = input.values[s.id];
    if (v === undefined) continue;
    if (!Number.isFinite(v) || v < s.validMin || v > s.validMax) {
      invalid.push({
        id: s.id,
        message: `${s.label.en} must be between ${fmt(s.validMin)} and ${fmt(s.validMax)}.`,
      });
      continue;
    }
    const { status, reason } = judge(s, v);
    results.push({
      id: s.id,
      label: s.label,
      unit: s.unit,
      unitSpeech: s.unitSpeech,
      value: v,
      status,
      acceptableText: acceptableText(s),
      permissibleText: permissibleText(s),
      reason,
      hint: s.hint,
    });
  }

  const ecoli: EcoliState = input.ecoli ?? "not_tested";
  const counts = {
    ok: results.filter((r) => r.status === "ok").length,
    caution: results.filter((r) => r.status === "caution").length,
    fail: results.filter((r) => r.status === "fail").length,
  };

  const tested = results.length > 0 || ecoli !== "not_tested";
  let verdict: Verdict;
  if (!tested) verdict = "no_data";
  else if (counts.fail > 0 || ecoli === "detected") verdict = "unsuitable";
  else if (counts.caution > 0) verdict = "tolerable";
  else verdict = "suitable";

  return { results, invalid, ecoli, verdict, counts };
}

// --------------------------------------------------------------- explanation
const M = {
  en: {
    suitable:
      "Good news. Everything you entered is within the acceptable limits of the BIS drinking water standard (IS 10500).",
    tolerable:
      "Some values are above the acceptable limit but within the permissible limit of the BIS drinking water standard (IS 10500). Use this water only if no better source is available, and inform the local water authority.",
    unsuitable:
      "This water is not suitable for drinking. At least one value is beyond the limits of the BIS drinking water standard (IS 10500).",
    no_data: "Please enter at least one measurement so that I can check it.",
    ecoli:
      "E. coli bacteria were detected. This indicates faecal contamination, and the standard requires none in a 100 millilitre sample.",
    closing:
      "This is a quick screening against the standard, not a laboratory certificate. Please confirm with an accredited water testing laboratory.",
  },
  hi: {
    suitable:
      "अच्छी खबर। आपने जो मान दर्ज किए हैं, वे सभी बीआईएस पेयजल मानक (IS 10500) की स्वीकार्य सीमा के भीतर हैं।",
    tolerable:
      "कुछ मान स्वीकार्य सीमा से ऊपर हैं, पर बीआईएस पेयजल मानक (IS 10500) की अनुमेय सीमा के भीतर हैं। इस पानी का उपयोग तभी करें जब कोई बेहतर स्रोत उपलब्ध न हो, और स्थानीय जल विभाग को सूचित करें।",
    unsuitable:
      "यह पानी पीने के लिए उपयुक्त नहीं है। कम से कम एक मान बीआईएस पेयजल मानक (IS 10500) की सीमा से अधिक है।",
    no_data: "कृपया कम से कम एक माप दर्ज करें ताकि मैं जाँच कर सकूँ।",
    ecoli:
      "ई. कोलाई बैक्टीरिया पाए गए। यह मल-जनित संदूषण का संकेत है, और मानक के अनुसार 100 मिलीलीटर के नमूने में यह बिल्कुल नहीं होना चाहिए।",
    closing:
      "यह मानक के अनुसार एक त्वरित जाँच है, प्रयोगशाला प्रमाणपत्र नहीं। कृपया मान्यता प्राप्त जल परीक्षण प्रयोगशाला से पुष्टि करें।",
  },
};

export function explain(report: WaterReport, lang: Lang): { text: string; speech: string } {
  const m = M[lang];
  const parts: string[] = [m[report.verdict]];

  if (report.verdict !== "no_data") {
    if (report.ecoli === "detected") {
      parts.push(`${m.ecoli} ${ECOLI_HINT[lang]}`);
    }

    const problems = report.results
      .filter((r) => r.status !== "ok")
      .sort((a, b) => (a.status === b.status ? 0 : a.status === "fail" ? -1 : 1));

    for (const p of problems.slice(0, 3)) {
      const unit = p.unitSpeech[lang];
      const valueText = unit ? `${fmt(p.value)} ${unit}` : fmt(p.value);
      const sentence =
        lang === "en"
          ? `${p.label.en} is ${valueText}, which is ${p.reason.en}.`
          : `${p.label.hi} ${valueText} है, जो ${p.reason.hi}।`;
      parts.push(`${sentence} ${p.hint[lang]}`);
    }

    const more = problems.length - 3;
    if (more > 0) {
      parts.push(
        lang === "en"
          ? `There ${more === 1 ? "is" : "are"} ${more} more value${more === 1 ? "" : "s"} outside the limits. Please see the table.`
          : `${more} और मान सीमा से बाहर हैं। कृपया तालिका देखें।`,
      );
    }

    parts.push(m.closing);
  }

  const text = parts.join(" ");
  // Spoken version: avoid reading the standard's number and say "P H" for pH.
  const speech = text.replace(" (IS 10500)", "").replace(/\bpH\b/g, "P H");
  return { text, speech };
}

// ------------------------------------------------------------ sample presets
export interface Sample {
  name: string;
  values: Partial<Record<ParamId, number>>;
  ecoli: EcoliState;
}

export const SAMPLES: Sample[] = [
  {
    name: "Good water",
    values: { ph: 7.4, turbidity: 0.6, tds: 310, chlorine: 0.4, fluoride: 0.6, nitrate: 20, hardness: 150 },
    ecoli: "not_detected",
  },
  {
    name: "High fluoride",
    values: { ph: 7.6, turbidity: 0.8, tds: 620, fluoride: 2.1, nitrate: 30 },
    ecoli: "not_detected",
  },
  {
    name: "Arsenic + bacteria",
    values: { ph: 9.1, turbidity: 7, arsenic: 0.08, iron: 0.9 },
    ecoli: "detected",
  },
];
