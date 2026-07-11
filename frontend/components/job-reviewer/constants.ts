import { ErrorCategory } from './types'

export const ERROR_CATEGORIES: ErrorCategory = {
  "Accuracy": ["Mistranslation", "Omission", "Addition"],
  "Terminology": ["Term inconsistency", "Term omission"],
  "Grammar": ["Syntax", "Morphology"],
  "Style": ["Tone/register", "Redundancy", "Ambiguity"],
  "Locale Conventions": ["Punctuation", "Date format", "Time format", "Number format"],
  "Formatting": ["Placeholder mismatch", "Tag mismatch"]
}

export const SEVERITY_LEVELS = ["Neutral", "Minor", "Major", "Critical"]

// Mock data for testing
export const MOCK_SEGMENT_DATA = [
  {
    segmentId: "1",
    source: "Agilent InfinityLab LC Solutions provide the broadest range of liquid chromatography options for any application and budget.",
    target: "Les solutions série LC Agilent InfinityLab offrent la plus large gamme d'options de chromatographie en phase liquide pour toutes les applications et tous les budgets.",
    editedTarget: "Les solutions LC Agilent InfinityLab offrent la plus large gamme d'options de chromatographie en phase liquide pour toutes les applications et tous les budgets.",
    rationale: "Error 1: The word \"série\" (series) was added without corresponding text in the source. This introduces information not present in the original text.",
    comment: "",
    errors: [{ category: "Accuracy - Addition", severity: "Minor" }],
    tb_matches: [
      { src: "liquid", trg: "liquide", score: 100 },
      { src: "range", trg: "gamme", score: 100 },
      { src: "application", trg: "application", score: 100 },
      { src: "LC", trg: "chromatographie en phase liquide", score: 100 }
    ]
  },
  {
    segmentId: "2",
    source: "With over 50 years of expertise in LC, you can trust the reliability of our instruments—consistently top-rated by your peers.",
    target: "Avec plus de 50 ans d'expertise en matière de LC, vous pouvez compter sur la fiabilité de nos instruments, qui sont toujours les mieux notés par vos pairs.",
    editedTarget: "Avec plus de 50 ans d'expertise en matière de chromatographie en phase liquide, vous pouvez compter sur la fiabilité de nos instruments, qui sont toujours les mieux notés par vos pairs.",
    rationale: "Error 1: The abbreviation \"LC\" should be expanded to \"chromatographie en phase liquide\" as specified in the TB matches for consistency.",
    comment: "",
    errors: [{ category: "Terminology - Term omission", severity: "Minor" }],
    tb_matches: [
      { src: "in", trg: "pouce", score: 100 },
      { src: "LC", trg: "chromatographie en phase liquide", score: 100 }
    ]
  },
  {
    segmentId: "3",
    source: "The chromatographic analysis was performed at room temperature using standard protocols.",
    target: "L'analyse chromatographique a été effectuée à température ambiante en utilisant des protocoles standard.",
    editedTarget: "L'analyse chromatographique a été effectuée à température ambiante en utilisant des protocoles standard.",
    rationale: "No changes required. The translation is accurate and follows proper French scientific terminology.",
    comment: "",
    errors: [],
    tb_matches: [
      { src: "chromatographic analysis", trg: "analyse chromatographique", score: 100 },
      { src: "room temperature", trg: "température ambiante", score: 100 },
      { src: "standard protocols", trg: "protocoles standard", score: 100 }
    ]
  },
  {
    segmentId: "4",
    source: "Results were analyzed using statistical software and validated through peer review.",
    target: "Les résultats ont été analysés en utilisant un logiciel statistique et validés par examen par les pairs.",
    editedTarget: "Les résultats ont été analysés à l'aide d'un logiciel statistique et validés par examen par les pairs.",
    rationale: "Error 1: \"à l'aide de\" is more formal and appropriate than \"en utilisant\" in this scientific context.",
    comment: "",
    errors: [{ category: "Style - Register", severity: "Minor" }],
    tb_matches: [
      { src: "results", trg: "résultats", score: 100 },
      { src: "statistical software", trg: "logiciel statistique", score: 100 },
      { src: "peer review", trg: "examen par les pairs", score: 100 }
    ]
  }
]

export const MOCK_CORPUS_DATA = [
  ["ID", "Source", "Target"],
  ["1", "Agilent InfinityLab LC Solutions provide the broadest range of liquid chromatography options for any application and budget.", "Les solutions série LC Agilent InfinityLab offrent la plus large gamme d'options de chromatographie en phase liquide pour toutes les applications et tous les budgets."],
  ["2", "With over 50 years of expertise in LC, you can trust the reliability of our instruments—consistently top-rated by your peers.", "Avec plus de 50 ans d'expertise en matière de LC, vous pouvez compter sur la fiabilité de nos instruments, qui sont toujours les mieux notés par vos pairs."],
  ["3", "The chromatographic analysis was performed at room temperature using standard protocols.", "L'analyse chromatographique a été effectuée à température ambiante en utilisant des protocoles standard."],
  ["4", "Results were analyzed using statistical software and validated through peer review.", "Les résultats ont été analysés en utilisant un logiciel statistique et validés par examen par les pairs."]
]

export const MOCK_TB_MATCHES = [
  { source: "method", target: "méthode" },
  { source: "HPLC method", target: "méthode HPLC" },
  { source: "method transfer", target: "transposition de méthode" },
  { source: "chromatography", target: "chromatographie" },
  { source: "analysis", target: "analyse" }
] 