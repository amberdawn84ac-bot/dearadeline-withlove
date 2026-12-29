/** Select displayed Scripture by its actual provenance, not an availability message. */
export interface DailyBreadSource {
  verse?: string | null;
  originalText?: string | null;
  originalVersion?: string | null;
  translationLabel?: string | null;
  sourceTranslation?: string | null;
  sourceVersion?: string | null;
  isFoxTranslation?: boolean | null;
}

export interface DailyBreadStudySource {
  hebrew_text?: string | null;
  original_version?: string | null;
  direct_translation?: string | null;
  fox_text?: string | null;
  source_version?: string | null;
  is_fox?: boolean | null;
}

const clean = (text?: string | null) => typeof text === 'string' ? text.trim() : '';

export function dailyBreadReading(daily?: DailyBreadSource | null, study?: DailyBreadStudySource | null) {
  const studyHebrew = clean(study?.hebrew_text);
  const dailyHebrew = clean(daily?.originalText);
  const hebrew = studyHebrew || dailyHebrew;
  const hebrewVersion = studyHebrew ? clean(study?.original_version) : clean(daily?.originalVersion);
  // A generated close rendering is supported only by its own source layer.
  const studyClose = studyHebrew ? clean(study?.direct_translation) : '';
  const dailyClose = dailyHebrew && clean(daily?.translationLabel).toLowerCase().startsWith('close rendering')
    ? clean(daily?.verse) : '';
  const close = studyClose || dailyClose;
  const studyFox = study?.is_fox && clean(study?.source_version) ? clean(study.fox_text) : '';
  const dailyFox = daily?.isFoxTranslation && clean(daily.sourceVersion) ? clean(daily.sourceTranslation) : '';
  const fox = studyFox || dailyFox;
  const foxVersion = studyFox ? clean(study?.source_version) : clean(daily?.sourceVersion);
  const passage = close || fox;
  const label = close
    ? studyClose ? 'Close rendering from the Masoretic Hebrew source text' : clean(daily?.translationLabel)
    : fox ? 'Everett Fox published translation'
    : hebrew ? 'Source text available; close rendering unavailable' : 'Source verification unavailable';
  const message = hebrew
    ? 'A close English rendering is temporarily unavailable. Read the Hebrew source.'
    : 'The Hebrew source could not be verified right now. No unverified rendering is shown.';
  return { hebrew, hebrewVersion, passage, label, message, foxComparison: close ? fox : '', foxVersion };
}
