export const ACTION_CARD_TYPE_OPTIONS = [
  {
    value: 'exchange_any_category',
    label: 'Обмен категории на выбор',
  },
  {
    value: 'exchange_fixed_category',
    label: 'Обмен конкретной категории',
  },
  {
    value: 'protect_from_vote',
    label: 'Защита от голосования',
  },
  {
    value: 'block_vote_against_owner',
    label: 'Запрет голосовать против владельца',
  },
  {
    value: 'force_reveal_category',
    label: 'Принудительное раскрытие',
  },
  {
    value: 'replace_fixed_category',
    label: 'Замена конкретной категории',
  },
]

export const ACTION_CARD_CATEGORIES = [
  { value: 'biology', label: 'Биология' },
  { value: 'profession', label: 'Профессия' },
  { value: 'physical_health', label: 'Физическое здоровье' },
  { value: 'mental_health', label: 'Психологическое здоровье' },
  { value: 'character', label: 'Характер' },
  { value: 'baggage', label: 'Багаж' },
  { value: 'hobby', label: 'Хобби' },
  { value: 'extra', label: 'Дополнительная информация' },
]

export const ACTION_CARD_CATEGORY_REQUIRED = new Set([
  'exchange_fixed_category',
  'force_reveal_category',
  'replace_fixed_category',
])
