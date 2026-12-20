// 番茄钟提醒语录库（经典短句，均为公版古籍/诗词）
// 倒计时结束时随机抽一句；pickPomodoroQuote 会避免连续两次抽到同一句。

export const POMODORO_QUOTES = [
  { text: '一张一弛，文武之道也。', source: '《礼记·杂记下》' },
  { text: '起居有常，不妄作劳。', source: '《黄帝内经·素问·上古天真论》' },
  { text: '久视伤血，久卧伤气，久坐伤肉，久立伤骨，久行伤筋。', source: '《黄帝内经·素问·宣明五气篇》' },
  { text: '日出而作，日入而息。', source: '《击壤歌》' },
  { text: '行到水穷处，坐看云起时。', source: '王维《终南别业》' },
  { text: '采菊东篱下，悠然见南山。', source: '陶渊明《饮酒·其五》' },
  { text: '非淡泊无以明志，非宁静无以致远。', source: '诸葛亮《诫子书》' },
  { text: '不积跬步，无以至千里；不积小流，无以成江海。', source: '荀子《劝学》' },
]

let lastIndex = -1

export function pickPomodoroQuote() {
  const n = POMODORO_QUOTES.length
  if (n <= 1) return POMODORO_QUOTES[0]

  let index = Math.floor(Math.random() * n)
  if (index === lastIndex) index = (index + 1) % n
  lastIndex = index
  return POMODORO_QUOTES[index]
}
