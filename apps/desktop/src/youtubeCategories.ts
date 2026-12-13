import type { YouTubeCategoryVideo } from "./api";

type ClassificationInput = { title: string; youtube_category?: string | null;
  youtube_description?: string | null; youtube_channel?: string | null };

export type CategoryGroup<T = YouTubeCategoryVideo> = {
  key: string;
  title: string;
  videos: { row: T; estimated: boolean; debunked: boolean }[];
};

type Rule = readonly [label: string, evidence: RegExp];

const mysteryRules: readonly Rule[] = [
  ["UFOs & extraterrestrials", /\b(?:ufo|uap|roswell|area 51|alien abduction|alien encounter|extraterrestrial sightings?)\b/i],
  ["Government secrecy & cover-up claims", /\b(?:government cover[- ]?up|classified files|government secrecy|mk[- ]?ultra|watergate)\b/i],
  ["Secret societies", /\b(?:secret societ(?:y|ies)|illuminati|freemasonry|skull and bones)\b/i],
  ["Alternate history & lost civilizations", /\b(?:alternate history|lost civilization|atlantis|ancient aliens|ancient astronauts)\b/i],
  ["Paranormal & cryptids", /\b(?:paranormal|ghost hunting|haunted house|bigfoot|cryptids?|loch ness)\b/i],
  ["Unexplained events", /\b(?:unexplained disappearance|bermuda triangle|dyatlov pass|unexplained events?)\b/i],
  ["Internet mysteries & urban legends", /\b(?:internet myster(?:y|ies)|urban legends?|creepypasta|cicada 3301)\b/i],
];

const topicRules: readonly Rule[] = [
  ["History", /\b(?:history of|historical documentary|roman empire|ancient egypt|ancient rome|ancient greece|medieval|archaeolog\w*|stalingrad|world war (?:ii|i|2|1)|wwii|cold war|civil war|d[- ]day)\b/i],
  ["Science & Nature", /\b(?:deep ocean|wildlife|ecosystem|marine biology|quantum physics|astronomy|apollo 11|black holes?|space exploration|natural history)\b/i],
  ["Technology", /\b(?:cpu benchmark|gpu benchmark|pc build|gaming pc|phone review|tech review|artificial intelligence|semiconductors?|computer science)\b/i],
  ["Gaming", /\b(?:gameplay|playthrough|speedrun|esports|boss fight|let['’]s play|cs2|counter[- ]strike|clash royale|clash of clans|valorant|minecraft|fortnite|league of legends)\b/i],
  ["Music", /\b(?:music video|lyric video|official audio|official mv|acoustic cover|live concert|full album|remastered audio)\b/i],
  ["Sports", /\b(?:match highlights|post[- ]match|nba highlights|ufc highlights|world cup highlights|premier league|f1 race)\b/i],
  ["News & Politics", /\b(?:breaking news|news bulletin|election results|press briefing|political analysis)\b/i],
  ["Film & TV", /\b(?:movie trailer|film review|movie review|film analysis|season finale|tv series review)\b/i],
  ["Animation", /\b(?:animated short|stop[- ]motion|animation breakdown|animated film)\b/i],
  ["Education", /\b(?:coding tutorial|math tutorial|lecture\s+\d+|course for beginners|exam preparation)\b/i],
  ["Business & Finance", /\b(?:stock market|personal finance|investing|earnings report|business case study|financial crisis)\b/i],
  ["Food & Cooking", /\b(?:recipe|meal prep|cooking tutorial|how to cook|taste test|street food)\b/i],
  ["Travel", /\b(?:travel guide|walking tour|road trip|travel vlog|things to do in)\b/i],
  ["Health & Fitness", /\b(?:workout|strength training|physical therapy|mental health|running training|yoga class)\b/i],
  ["DIY & Crafts", /\b(?:woodworking|do it yourself|craft tutorial|crochet pattern|home renovation|diy project)\b/i],
  ["Comedy", /\b(?:stand[- ]up comedy|comedy sketch|improv comedy|stand[- ]up special)\b/i],
  ["Pop Culture & Commentary", /\b(?:pop culture|celebrity news|internet drama|culture commentary|reaction video)\b/i],
  ["Cars & Transportation", /\b(?:car review|test drive|train journey|classic cars|automotive engineering|aviation documentary)\b/i],
  ["Lifestyle & Vlogs", /\b(?:day in my life|weekly vlog|daily vlog|morning routine|room tour)\b/i],
  ["Art & Design", /\b(?:watercolor painting|graphic design|character design|drawing tutorial|photography tips|typography)\b/i],
];

const documentaryRules: readonly Rule[] = [
  ["War & geopolitics", /\b(?:stalingrad|war|wwii|geopolitics|d[- ]day|invasion|military)\b/i],
  ["True crime", /\b(?:true crime|cold case|serial killer|murder case)\b/i],
  ["History & archaeology", /\b(?:history|historical|ancient|roman empire|medieval|archaeolog\w*|roswell incident|watergate)\b/i],
  ["Science & space", /\b(?:astronomy|apollo 11|space|quantum|scientific|black holes?)\b/i],
  ["Nature & wildlife", /\b(?:deep ocean|wildlife|nature|ecosystem|marine biology|animal migration)\b/i],
  ["Biographies", /\b(?:biography|life story|life of|portrait of)\b/i],
  ["Society & culture", /\b(?:society|culture|communities|social movements?)\b/i],
  ["Technology & industry", /\b(?:technology|industry|engineering|semiconductors?|artificial intelligence)\b/i],
  ["Business & finance", /\b(?:finance|financial crisis|business|stock market|economics)\b/i],
];

const documentaryFromTopic: Record<string, string> = {
  History: "History & archaeology",
  "Science & Nature": "Science & space",
  Technology: "Technology & industry",
  "Business & Finance": "Business & finance",
};

const formatRules: readonly Rule[] = [
  ["Tutorial", /\b(?:tutorial|step[- ]by[- ]step|how to)\b/i],
  ["Review", /\b(?:review|test drive)\b/i],
  ["Interview & podcast", /\b(?:interview|podcast)\b/i],
  ["Livestream", /\b(?:live stream|livestream|stream vod)\b/i],
  ["Highlights", /\bhighlights\b/i],
  ["Trailer", /\b(?:official trailer|teaser trailer|movie trailer)\b/i],
];

const reportedTopics: Record<string, string> = {
  "science & technology": "Technology",
  "film & animation": "Film & TV",
  "autos & vehicles": "Cars & Transportation",
  "travel & events": "Travel",
  "people & blogs": "Lifestyle & Vlogs",
  "news & politics": "News & Politics",
  gaming: "Gaming", education: "Education", music: "Music", sports: "Sports", comedy: "Comedy",
};

const gamingHandle = /^@[\p{L}\p{N}_.-]*(?:cs2|esports|valorant|minecraft|fortnite|gaming)$/iu;
const debunking = /\b(?:debunk(?:ing|ed)?|fact[- ]check(?:ing|ed)?)\b/i;
const conspiracySignals = /\b(?:conspiracy theor(?:y|ies)|moon landing hoax|flat earth theory)\b/i;
const documentary = /\b(?:documentar(?:y|ies)|docuseries|documentary film)\b/i;

function findMatches(text: string, rules: readonly Rule[]) {
  return rules.filter(([, pattern]) => pattern.test(text)).map(([label]) => label);
}

export function classifyYouTubeVideo(row: ClassificationInput) {
  const title = row.title;
  const description = row.youtube_description ?? "";
  const reported = row.youtube_category?.trim().toLowerCase();
  const provider = reported && Object.hasOwn(reportedTopics, reported) ? reportedTopics[reported] : undefined;
  const titleTopics = findMatches(title, topicRules);
  const titleMysteries = findMatches(title, mysteryRules);
  const useDescriptionForMystery = !titleTopics.length && !titleMysteries.length && !conspiracySignals.test(title);
  const descriptionMysteries = useDescriptionForMystery ? findMatches(description, mysteryRules) : [];
  const mysteryMatches = titleMysteries.length ? titleMysteries : descriptionMysteries;
  const mystery = mysteryMatches.length === 1 ? mysteryMatches[0] : undefined;
  const isMystery = Boolean(mysteryMatches.length || conspiracySignals.test(title) ||
    (useDescriptionForMystery && conspiracySignals.test(description)));
  const isDebunk = isMystery && (debunking.test(title) || debunking.test(description));

  const descriptionTopics = titleTopics.length === 1 ? [] : findMatches(description, topicRules);
  const candidates = titleTopics.length > 1 ? titleTopics : descriptionTopics;
  let topic: string | undefined;
  if (isMystery) topic = "Conspiracy & Mystery";
  else if (titleTopics.length === 1) topic = titleTopics[0];
  else if (titleTopics.length > 1) {
    const supported = titleTopics.filter(value => descriptionTopics.includes(value));
    if (supported.length === 1) topic = supported[0];
  } else if (descriptionTopics.length === 1) topic = descriptionTopics[0];
  else if (!candidates.length && !provider && row.youtube_channel && gamingHandle.test(row.youtube_channel)) topic = "Gaming";

  const useProvider = !topic && Boolean(provider && (!candidates.length || candidates.includes(provider)));
  if (useProvider) topic = provider;

  const format = documentary.test(title) || /\b(?:this|a|the full) (?:\w+ ){0,2}documentary (?:follows|explores|about|on|investigates|traces|looks)\b/i.test(description)
    ? "Documentary" : findMatches(title, formatRules)[0];
  const documentaryTopic = format === "Documentary"
    ? findMatches(title, documentaryRules)[0] ?? findMatches(description, documentaryRules)[0]
      ?? (topic ? documentaryFromTopic[topic] : undefined) ?? mystery ?? "General documentaries"
    : undefined;
  return {
    topic: topic ?? "Uncategorized",
    estimated: Boolean(topic) && !useProvider && topic !== provider,
    format,
    documentaryTopic,
    mysteryTopic: isMystery ? mystery ?? (isDebunk ? "Debunking & fact-checking" : "General conspiracy & mystery") : undefined,
    debunked: isDebunk,
  };
}

function addToGroup<T>(groups: Map<string, CategoryGroup<T>>, title: string, entry: CategoryGroup<T>["videos"][number]) {
  const key = title.toLowerCase();
  const group = groups.get(key) ?? { key, title, videos: [] };
  group.videos.push(entry);
  groups.set(key, group);
}

export function youtubeCategories<T extends ClassificationInput>(rows: readonly T[]) {
  const topics = new Map<string, CategoryGroup<T>>();
  const documentaries = new Map<string, CategoryGroup<T>>();
  const mysteries = new Map<string, CategoryGroup<T>>();
  for (const row of rows) {
    const result = classifyYouTubeVideo(row);
    const entry = { row, estimated: result.estimated, debunked: result.debunked };
    addToGroup(topics, result.topic, entry);
    if (result.documentaryTopic) addToGroup(documentaries, result.documentaryTopic, entry);
    if (result.mysteryTopic) addToGroup(mysteries, result.mysteryTopic, entry);
  }
  const byCount = (a: CategoryGroup<T>, b: CategoryGroup<T>) =>
    b.videos.length - a.videos.length || a.title.localeCompare(b.title);
  return {
    topics: [...topics.values()].sort(byCount),
    documentaries: [...documentaries.values()].sort(byCount),
    mysteries: [...mysteries.values()].sort(byCount),
  };
}
