// Taste-type test: questions, scoring and type copy. Axis order matches the backend type code:
// energy (C 잔잔한 / U 신나는), mood (B 밝은 / M 애절한), origin (A 애니·보카로 / J J-POP),
// sound (R 생악기 / E 전자음). Negative weights lean to the first pole.
// `hikigatari` is a preference outside the type code (-: backing tracks, +: 弾き語り streams); it only
// reweights which singers match.
import type { AxisScores, TasteStyle } from '@/api/quiz'

export type Axis = keyof AxisScores
type Weights = Partial<Record<Axis | 'hikigatari', number>>
export interface TasteOption {
  label: string
  weights: Weights
  style?: TasteStyle
}
export interface TasteQuestion {
  prompt: string
  options: TasteOption[]
}

export const AXIS_LABELS: Record<
  Axis,
  { name: string; poles: [string, string]; letters: [string, string] }
> = {
  energy: { name: '에너지', poles: ['잔잔한', '신나는'], letters: ['C', 'U'] },
  mood: { name: '감정', poles: ['밝은', '애절한'], letters: ['B', 'M'] },
  origin: { name: '장르', poles: ['애니·보카로', 'J-POP'], letters: ['A', 'J'] },
  sound: { name: '사운드', poles: ['생악기', '전자음'], letters: ['R', 'E'] },
}
export const AXES = Object.keys(AXIS_LABELS) as Axis[]

export const QUESTIONS: TasteQuestion[] = [
  {
    prompt: '노래방에서 첫 곡으로 고르는 건?',
    options: [
      { label: '분위기를 띄우는 신나는 애니 OP', weights: { energy: 2, origin: -1, mood: -1 } },
      { label: '목 풀기 좋은 잔잔한 발라드', weights: { energy: -2, mood: 1 } },
      { label: '요즘 차트에 있는 J-POP 히트곡', weights: { origin: 2 } },
      { label: '보카로 고속곡으로 바로 승부', weights: { energy: 1, origin: -1, sound: 2 } },
    ],
  },
  {
    prompt: '밤에 혼자 이어폰을 꽂았다. 먼저 손이 가는 건?',
    options: [
      { label: '피아노 한 대로 시작하는 조용한 곡', weights: { energy: -2, sound: -1 } },
      { label: '기타가 터지는 밴드 사운드', weights: { energy: 1, sound: -2 } },
      { label: '신스가 반짝이는 보카로 곡', weights: { sound: 2, origin: -1 } },
      { label: '애니 OP 플레이리스트', weights: { origin: -2, energy: 1 } },
    ],
  },
  {
    prompt: '가사에서 가장 끌리는 이야기는?',
    options: [
      { label: '이별·후회처럼 마음 아픈 이야기', weights: { mood: 2 } },
      { label: '앞으로 나아가자는 응원', weights: { mood: -2, energy: 1 } },
      { label: '일상의 소소한 행복', weights: { mood: -2, energy: -1 } },
      { label: '어둡고 날 선 세계관', weights: { mood: 2, energy: 1 } },
    ],
  },
  {
    prompt: '우타와꾸 방송을 켰다. 이런 흐름이면 최고!',
    options: [
      { label: '시작부터 끝까지 텐션 MAX', weights: { energy: 2 } },
      { label: '차분한 곡으로 천천히', weights: { energy: -2 } },
      { label: '밝은 곡 위주로 기분 좋게', weights: { mood: -2 } },
      { label: '마지막엔 꼭 눈물 나는 곡', weights: { mood: 2, energy: -1 } },
    ],
  },
  {
    prompt: '애니를 볼 때 오프닝은?',
    options: [
      { label: '매번 끝까지 듣는다. OP가 본편', weights: { origin: -2 } },
      { label: '가끔 넘긴다', weights: { origin: 1 } },
      { label: '애니 자체를 잘 안 본다', weights: { origin: 2 } },
      { label: 'OP보다 엔딩곡이 더 좋다', weights: { origin: -1, energy: -1, mood: 1 } },
    ],
  },
  {
    prompt: '하나만 가질 수 있다면 어떤 악기?',
    options: [
      { label: '일렉 기타', weights: { sound: -2, energy: 1 } },
      { label: '그랜드 피아노', weights: { sound: -1, energy: -1 } },
      { label: '신디사이저', weights: { sound: 2 } },
      { label: '노트북과 작곡 프로그램', weights: { sound: 2, origin: -1 } },
    ],
  },
  {
    prompt: '비 오는 날 창밖을 보며 듣는다면?',
    options: [
      { label: '비와 어울리는 애절한 발라드', weights: { mood: 2, energy: -1 } },
      { label: '기분 전환용 밝은 팝', weights: { mood: -2, energy: 1 } },
      { label: '로파이·칠한 전자음', weights: { sound: 2, energy: -1 } },
      { label: '어쿠스틱 기타 한 대', weights: { sound: -2, energy: -1 } },
    ],
  },
  {
    prompt: '친구에게 추천하고 싶은 노래는?',
    options: [
      { label: '누구나 아는 국민 J-POP', weights: { origin: 2 } },
      { label: '아는 사람만 아는 보카로 명곡', weights: { origin: -2, sound: 1 } },
      { label: '이번 분기 애니 주제가', weights: { origin: -2, energy: 1 } },
      { label: '밴드의 숨은 명곡', weights: { origin: 1, sound: -2 } },
    ],
  },
  {
    prompt: '운동할 때 플레이리스트는?',
    options: [
      { label: '빠른 비트의 전자음', weights: { energy: 2, sound: 2 } },
      { label: '질주하는 록', weights: { energy: 2, sound: -2 } },
      { label: '운동할 때도 잔잔한 곡', weights: { energy: -2 } },
      { label: '애니 전투 장면에 나오던 곡', weights: { energy: 1, origin: -2 } },
    ],
  },
  {
    prompt: '노래가 끝난 뒤 남았으면 하는 감정은?',
    options: [
      { label: '가슴이 먹먹한 슬픔', weights: { mood: 2 } },
      { label: '따뜻한 위로', weights: { mood: -1, energy: -1 } },
      { label: '두근거리는 설렘', weights: { mood: -2, energy: 1 } },
      { label: '소름 돋는 카타르시스', weights: { mood: 1, energy: 2 } },
    ],
  },
  {
    prompt: '좋아하는 보컬 스타일은?',
    options: [
      { label: '숨소리까지 들리는 위스퍼', weights: { energy: -2, sound: -1 } },
      { label: '시원하게 뻗는 고음', weights: { energy: 2 } },
      { label: '기계처럼 정확한 보카로풍', weights: { sound: 2, origin: -1 } },
      { label: '담담하게 이야기하듯', weights: { energy: -1, origin: 1, mood: 1 } },
    ],
  },
  {
    prompt: '오늘 하루를 노래 한 곡으로 끝낸다면?',
    options: [
      { label: '내일도 힘내자는 밝은 곡', weights: { mood: -2, energy: 1 } },
      { label: '하루를 정리하는 조용한 곡', weights: { energy: -2, mood: 1 } },
      { label: '좋아하는 애니의 엔딩곡', weights: { origin: -2, energy: -1 } },
      { label: '요즘 빠져 있는 J-POP 신곡', weights: { origin: 2 } },
    ],
  },
  {
    prompt: 'VTuber가 기타나 피아노를 직접 치면서 부르는 히키가타리(弾き語り) 방송은?',
    options: [
      { label: '제일 좋아요. 연주 소리까지 듣고 싶어요', weights: { hikigatari: 2, sound: -1 } },
      { label: '가끔 있으면 좋아요', weights: { hikigatari: 1 } },
      { label: '상관없어요. 노래만 좋으면 돼요', weights: {} },
      { label: '반주 음원에 맞춰 부르는 게 더 좋아요', weights: { hikigatari: -2 } },
    ],
  },
  {
    prompt: '좋아하는 곡이 새 버전으로 나왔어요. 어떤 버전을 먼저 들어볼래요?',
    options: [
      {
        label: '기타 리프가 귀에 걸리고 후렴에서 밴드가 한꺼번에 터져요',
        weights: {},
        style: 'rock',
      },
      { label: '피아노와 목소리로 시작해 후렴에서 감정이 차올라요', weights: {}, style: 'ballad' },
      { label: '반짝이는 신시사이저가 멜로디를 이끌어요', weights: {}, style: 'synth-pop' },
      { label: '일정한 킥과 반복되는 후렴에 몸이 먼저 움직여요', weights: {}, style: 'dance-pop' },
      {
        label: '피아노와 베이스가 주고받고 연주 사이에 즉흥적인 변화가 생겨요',
        weights: {},
        style: 'style-jazz-jazz',
      },
      { label: '어떤 편곡이든 괜찮아요', weights: {} },
    ],
  },
  {
    prompt: '처음 듣는 곡을 저장한다면, 어떤 장면이 가장 기억에 남을 것 같나요?',
    options: [
      {
        label: '리듬이 살짝 비켜 가고 악기들이 서로 대답하는 순간',
        weights: {},
        style: 'style-jazz-jazz',
      },
      {
        label: '한 번 들은 후렴에 발걸음이 저절로 맞아 들어가는 순간',
        weights: {},
        style: 'dance-pop',
      },
      {
        label: '속삭이던 목소리가 마지막 한 소절에서 크게 열리는 순간',
        weights: {},
        style: 'ballad',
      },
      {
        label: '여러 겹의 전자 멜로디가 겹쳐지며 새로운 소리가 나는 순간',
        weights: {},
        style: 'synth-pop',
      },
      {
        label: '드럼 필인 다음에 기타와 베이스가 힘 있게 들어오는 순간',
        weights: {},
        style: 'rock',
      },
      { label: '그날 기분에 따라 달라요', weights: {} },
    ],
  },
]

export function restoreTasteAnswers(answers: unknown): (number | null)[] {
  return QUESTIONS.map((question, index) => {
    const answer: unknown = Array.isArray(answers) ? answers[index] : undefined
    return typeof answer === 'number' && Number.isInteger(answer) && question.options[answer]
      ? answer
      : null
  })
}

export function preferredTasteStyles(answers: (number | null)[]): TasteStyle[] {
  return QUESTIONS.flatMap((question, index) => {
    const answer = answers[index]
    const style = answer == null ? undefined : question.options[answer]?.style
    return style ? [style] : []
  })
}

/** Axis scores in [-1, 1]: answer weights divided by the largest total the answers could reach. */
export function scoreAnswers(answers: (number | null)[]): AxisScores {
  const scores = { energy: 0, mood: 0, origin: 0, sound: 0 }
  const reach = { energy: 0, mood: 0, origin: 0, sound: 0 }
  QUESTIONS.forEach((question, index) => {
    for (const axis of AXES)
      reach[axis] += Math.max(...question.options.map((o) => Math.abs(o.weights[axis] ?? 0)))
    const choice = answers[index]
    if (choice == null) return
    for (const axis of AXES) scores[axis] += question.options[choice]?.weights[axis] ?? 0
  })
  for (const axis of AXES) {
    const value = reach[axis] ? scores[axis] / reach[axis] : 0
    scores[axis] = Math.max(-1, Math.min(1, value))
  }
  return scores
}

/** Hikigatari preference in [-1, 1] (0 when unanswered or indifferent). */
export function scoreHikigatari(answers: (number | null)[]) {
  let score = 0
  let reach = 0
  QUESTIONS.forEach((question, index) => {
    reach += Math.max(...question.options.map((o) => Math.abs(o.weights.hikigatari ?? 0)))
    const choice = answers[index]
    if (choice != null) score += question.options[choice]?.weights.hikigatari ?? 0
  })
  return reach ? Math.max(-1, Math.min(1, score / reach)) : 0
}

export function typeCode(scores: AxisScores) {
  return AXES.map((axis) => AXIS_LABELS[axis].letters[scores[axis] >= 0 ? 1 : 0]).join('')
}

export const TYPES: Record<string, { name: string; description: string }> = {
  CBAR: {
    name: '포근한 애니 엔딩형',
    description: '지브리나 애니 엔딩처럼 따뜻한 생악기 곡에 마음이 놓여요.',
  },
  CBAE: {
    name: '별빛 보카로 산책형',
    description: '잔잔하지만 반짝이는 전자음, 밤하늘 같은 보카로·애니 곡을 좋아해요.',
  },
  CBJR: {
    name: '햇살 어쿠스틱형',
    description: '기타·피아노로 부르는 따뜻한 J-POP 발라드가 하루를 채워 줘요.',
  },
  CBJE: {
    name: '한밤 시티팝 드라이브형',
    description: '차분하고 산뜻한 전자음 J-POP을 틀어 놓고 창밖을 보는 타입이에요.',
  },
  CMAR: {
    name: '애니 엔딩 눈물형',
    description: '피아노로 시작해 현악이 차오르는 애니 발라드에 약해요.',
  },
  CMAE: {
    name: '새벽 감성 보카로형',
    description: '새벽에 혼자 듣는 쓸쓸한 보카로·전자음 발라드가 취향이에요.',
  },
  CMJR: {
    name: '새벽 감성 밴드형',
    description: '이별과 후회를 담담하게 부르는 밴드·발라드 곡에 오래 머물러요.',
  },
  CMJE: {
    name: '로파이 야행성형',
    description: '칠한 전자음 위에 쓸쓸한 가사가 흐르는 곡을 반복 재생해요.',
  },
  UBAR: {
    name: '애니 OP 열혈형',
    description: '기타가 터지는 애니 오프닝 한 곡이면 텐션이 바로 올라가요.',
  },
  UBAE: {
    name: '아이돌 무대 센터형',
    description: '반짝이는 신스와 콜이 있는 애니송·아이돌 곡이 최고예요.',
  },
  UBJR: {
    name: '청춘 록 페스형',
    description: '밝고 시원하게 달리는 J-POP 밴드 곡과 함께 뛰고 싶어요.',
  },
  UBJE: {
    name: '댄스 팝 파티형',
    description: '신나는 전자음 J-POP으로 분위기를 끌어올리는 타입이에요.',
  },
  UMAR: {
    name: '비극 히어로 질주형',
    description: '어둡고 강렬한 애니 록, 소름 돋는 클라이맥스를 사랑해요.',
  },
  UMAE: {
    name: '고속 보카로 광기형',
    description: '빠르고 날 선 보카로·전자음 곡을 숨 쉴 틈 없이 몰아 들어요.',
  },
  UMJR: {
    name: '감성 록 질주형',
    description: '쓸쓸한 가사인데 템포는 빠른, 달리는 밴드 곡이 취향이에요.',
  },
  UMJE: {
    name: '다크 팝 무대형',
    description: '어둡고 빠른 전자음 J-POP, 무대를 뒤집는 강한 곡에 끌려요.',
  },
}
