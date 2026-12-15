export const CHARACTER_FIELDS = [
  { key: 'biology', label: 'Биология' },
  { key: 'profession', label: 'Профессия' },
  { key: 'physical_health', label: 'Физическое здоровье' },
  { key: 'mental_health', label: 'Психологическое здоровье' },
  { key: 'character', label: 'Характер' },
  { key: 'baggage', label: 'Багаж' },
  { key: 'hobby', label: 'Хобби' },
  { key: 'extra', label: 'Дополнительная информация' },
]

export const CARD_FIELDS = [
  { name: 'label', label: 'Название карточки' },
  ...CHARACTER_FIELDS.map((field) => ({
    name: field.key,
    label: field.label,
  })),
]
