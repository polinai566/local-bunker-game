const CATEGORY_OPTIONS = [
  { value: 'biology', label: 'Биология' },
  { value: 'profession', label: 'Профессия' },
  { value: 'physical_health', label: 'Физическое здоровье' },
  { value: 'mental_health', label: 'Психологическое здоровье' },
  { value: 'character', label: 'Характер' },
  { value: 'baggage', label: 'Багаж' },
  { value: 'hobby', label: 'Хобби' },
  { value: 'extra', label: 'Дополнительная информация' },
]

const NODE_OPTIONS = [
  { value: 'and', label: 'И — все условия' },
  { value: 'or', label: 'ИЛИ — любое условие' },
  { value: 'not', label: 'НЕ — отрицание' },
  { value: 'exists', label: 'Есть подходящий игрок' },
  { value: 'count', label: 'Количество подходящих игроков' },
  { value: 'world_card', label: 'Открытие события или помещения' },
]

const STRING_COMPARISONS = [
  { value: 'equals', label: 'равно' },
  { value: 'not_equals', label: 'не равно' },
  { value: 'contains', label: 'содержит' },
  { value: 'not_contains', label: 'не содержит' },
  { value: 'is_empty', label: 'пустое значение' },
  { value: 'is_not_empty', label: 'не пустое значение' },
]

const NUMBER_COMPARISONS = [
  { value: 'number_eq', label: '=' },
  { value: 'number_gt', label: '>' },
  { value: 'number_gte', label: '>=' },
  { value: 'number_lt', label: '<' },
  { value: 'number_lte', label: '<=' },
]

const COUNT_COMPARISONS = [
  { value: 'eq', label: '=' },
  { value: 'ne', label: '≠' },
  { value: 'gt', label: '>' },
  { value: 'gte', label: '≥' },
  { value: 'lt', label: '<' },
  { value: 'lte', label: '≤' },
]

const MAX_CHILDREN = 20
const MAX_DEPTH = 12

function getAvailableNodeOptions(worldCards, selectedValue = null) {
  return NODE_OPTIONS.filter(
    (option) =>
      option.value !== 'world_card' ||
      worldCards.length > 0 ||
      selectedValue === 'world_card',
  )
}

function collectVariables(node, result = new Set()) {
  if (!node || typeof node !== 'object') {
    return result
  }

  if (
    (node.op === 'exists' || node.op === 'count') &&
    typeof node.var === 'string'
  ) {
    result.add(node.var)
  }

  if (Array.isArray(node.conditions)) {
    node.conditions.forEach((child) =>
      collectVariables(child, result),
    )
  }

  if (node.condition) {
    collectVariables(node.condition, result)
  }

  if (node.where) {
    collectVariables(node.where, result)
  }

  return result
}

function createVariable(usedVariables) {
  let index = 1

  while (usedVariables.has(`player${index}`)) {
    index += 1
  }

  const variable = `player${index}`

  usedVariables.add(variable)

  return variable
}

function createCategoryNode(player) {
  return {
    op: 'category',
    player,
    category_key: 'profession',
    comparison: 'contains',
    value: 'Врач',
  }
}

function createConditionNode(
  type,
  scope,
  usedVariables,
  worldCards = [],
) {
  if (type === 'category') {
    if (scope.length === 0) {
      return null
    }

    return createCategoryNode(scope[0].name)
  }

  if (type === 'world_card') {
    const card = worldCards[0]

    if (!card) {
      return null
    }

    return {
      op: 'world_card',
      card_type: card.card_type,
      card_title: card.title,
      opened: true,
    }
  }

  if (type === 'exists') {
    const variable = createVariable(usedVariables)

    return {
      op: 'exists',
      var: variable,
      where: createCategoryNode(variable),
    }
  }

  if (type === 'count') {
    const variable = createVariable(usedVariables)

    return {
      op: 'count',
      var: variable,
      where: createCategoryNode(variable),
      comparison: 'gte',
      value: 2,
    }
  }

  if (type === 'not') {
    return {
      op: 'not',
      condition: createConditionNode(
        'exists',
        scope,
        usedVariables,
        worldCards,
      ),
    }
  }

  if (type === 'and' || type === 'or') {
    return {
      op: type,
      conditions: [
        createConditionNode(
          'exists',
          scope,
          usedVariables,
          worldCards,
        ),
        createConditionNode(
          'exists',
          scope,
          usedVariables,
          worldCards,
        ),
      ],
    }
  }

  return null
}

function updateAtPath(root, path, updater) {
  if (path.length === 0) {
    return updater(root)
  }

  const [first, ...rest] = path

  if (typeof first === 'number') {
    const copy = [...root]

    copy[first] = updateAtPath(
      root[first],
      rest,
      updater,
    )

    return copy
  }

  return {
    ...root,
    [first]: updateAtPath(
      root[first],
      rest,
      updater,
    ),
  }
}

function Field({ label, children }) {
  return (
    <label className="ending-condition-field">
      <span>{label}</span>
      {children}
    </label>
  )
}

function NodeTypeSelect({
  value,
  scope,
  worldCards = [],
  onChange,
  disabled = false,
}) {
  const availableOptions = getAvailableNodeOptions(
    worldCards,
    value,
  )

  return (
    <select
      className="ending-condition-select"
      value={value}
      disabled={disabled}
      onChange={(event) =>
        onChange(event.target.value)
      }
    >
      {availableOptions.map((option) => (
        <option
          key={option.value}
          value={option.value}
        >
          {option.label}
        </option>
      ))}

      {scope.length > 0 && (
        <option value="category">
          Проверка характеристики игрока
        </option>
      )}
    </select>
  )
}

function DifferentFromField({
  node,
  scope,
  onChange,
}) {
  if (scope.length === 0) {
    return null
  }

  return (
    <Field label="Игрок должен отличаться от">
      <select
        className="ending-condition-select"
        value={node.different_from || ''}
        onChange={(event) =>
          onChange({
            different_from: event.target.value || undefined,
          })
        }
      >
        <option value="">Не ограничивать</option>

        {scope
          .filter((item) => item.name !== node.var)
          .map((item) => (
            <option
              key={item.name}
              value={item.name}
            >
              Игрок ({item.name})
            </option>
          ))}
      </select>
    </Field>
  )
}

function ConditionNodeEditor({
  node,
  root,
  path,
  scope,
  onChange,
  onRemove,
  depth = 1,
  worldCards = [],
}) {

  if (!node || depth > MAX_DEPTH) {
    return (
      <p className="field-hint">
        Некорректное или слишком глубокое условие.
      </p>
    )
  }

  const update = (patch) => {
    onChange(
      updateAtPath(
        root,
        path,
        (current) => ({
          ...current,
          ...patch,
        }),
      ),
    )
  }

  const replaceNode = (type) => {
    const usedVariables = collectVariables(root)

    const replacement = createConditionNode(
      type,
      scope,
      usedVariables,
      worldCards
    )

    if (!replacement) return

    onChange(
      updateAtPath(
        root,
        path,
        () => replacement,
      ),
    )
  }

  const nestedScope = (
    node.op === 'exists' || node.op === 'count'
  )
    ? [
        ...scope,
        {
          name: node.var,
          label: `Игрок (${node.var})`,
        },
      ]
    : scope

  const comparisonOptions = [
    ...STRING_COMPARISONS,
    ...NUMBER_COMPARISONS,
  ]

  function addChild(type) {
    if (
      depth >= MAX_DEPTH ||
      node.conditions.length >= MAX_CHILDREN
    ) {
      return
    }

    const usedVariables = collectVariables(root)

    const child = createConditionNode(
      type,
      scope,
      usedVariables,
      worldCards
    )

    if (!child) return

    update({
      conditions: [
        ...node.conditions,
        child,
      ],
    })
  }

  function removeChild(index) {
    update({
      conditions: node.conditions.filter(
        (_, i) => i !== index,
      ),
    })
  }

  function updateComparison(comparison) {
    const next = {
      ...node,
      comparison,
    }

    if (
      comparison === 'is_empty' ||
      comparison === 'is_not_empty'
    ) {
      delete next.value
    } else if (
      NUMBER_COMPARISONS.some(
        (item) => item.value === comparison,
      )
    ) {
      if (
        !Number.isFinite(Number(next.value)) ||
        typeof next.value === 'boolean'
      ) {
        next.value = 18
      } else {
        next.value = Number(next.value)
      }
    } else if (
      typeof next.value !== 'string'
    ) {
      next.value = 'Врач'
    }

    onChange(
      updateAtPath(
        root,
        path,
        () => next,
      ),
    )
  }

  return (
    <div className="ending-condition-node">
      <div className="ending-condition-node-header">
        <NodeTypeSelect
          value={node.op}
          scope={scope}
          onChange={replaceNode}
          worldCards={worldCards}
        />

        {onRemove && (
          <button
            type="button"
            className="text-button text-button-danger"
            onClick={onRemove}
          >
            Удалить
          </button>
        )}
      </div>

      {(node.op === 'and' || node.op === 'or') && (
        <>
          <div className="ending-condition-children">
            {node.conditions.map((child, index) => (
              <ConditionNodeEditor
                key={index}
                node={child}
                root={root}
                path={[
                  ...path,
                  'conditions',
                  index,
                ]}
                scope={scope}
                onChange={onChange}
                onRemove={
                  node.conditions.length > 2
                    ? () => removeChild(index)
                    : undefined
                }
                depth={depth + 1}
                worldCards={worldCards}
              />
            ))}
          </div>

          <div className="ending-condition-actions">
            <select
              className="ending-condition-select"
              value=""
              disabled={
                depth >= MAX_DEPTH ||
                node.conditions.length >= MAX_CHILDREN
              }
              onChange={(event) =>
                addChild(event.target.value)
              }
            >
              <option value="" disabled>
                Добавить вложенное условие...
              </option>

              {getAvailableNodeOptions(worldCards).map((option) => (
                <option
                  key={option.value}
                  value={option.value}
                >
                  {option.label}
                </option>
              ))}

              {scope.length > 0 && (
                <option value="category">
                  Проверка характеристики игрока
                </option>
              )}
            </select>
          </div>

          {node.conditions.length <= 2 && (
            <p className="ending-condition-hint">
              В группе должно быть не менее двух условий.
            </p>
          )}
        </>
      )}

      {node.op === 'not' && (
        <div className="ending-condition-children">
          <ConditionNodeEditor
            node={node.condition}
            root={root}
            path={[...path, 'condition']}
            scope={scope}
            onChange={onChange}
            depth={depth + 1}
            worldCards={worldCards}
          />
        </div>
      )}

      {node.op === 'world_card' && (
        <div className="ending-condition-fields">
          <Field label="Событие или помещение">
            {(() => {
              const selectedIndex = worldCards.findIndex(
                (card) =>
                  card.card_type === node.card_type &&
                  card.title === node.card_title,
              )

              const selectedValue =
                selectedIndex === -1
                  ? 'missing'
                  : String(selectedIndex)

              return (
                <select
                  className="ending-condition-select"
                  value={selectedValue}
                  onChange={(event) => {
                    const card = worldCards[
                      Number(event.target.value)
                    ]

                    if (!card) return

                    update({
                      card_type: card.card_type,
                      card_title: card.title,
                    })
                  }}
                >
                  {selectedIndex === -1 && (
                    <option value="missing" disabled>
                      Не найдена в текущей колоде: {node.card_title}
                    </option>
                  )}

                  {worldCards.map((card, index) => (
                    <option
                      key={`${card.card_type}-${index}`}
                      value={String(index)}
                    >
                      {card.card_type === 'event'
                        ? 'Событие'
                        : 'Помещение'}
                      {' — '}
                      {card.title}
                    </option>
                  ))}
                </select>
              )
            })()}
          </Field>

          <Field label="Проверяемое состояние">
            <select
              className="ending-condition-select"
              value={node.opened ? 'opened' : 'not_opened'}
              onChange={(event) =>
                update({
                  opened: event.target.value === 'opened',
                })
              }
            >
              <option value="opened">
                Карта была открыта
              </option>

              <option value="not_opened">
                Карта не была открыта
              </option>
            </select>
          </Field>
        </div>
      )}

      {(node.op === 'exists' || node.op === 'count') && (
        <>
          <div className="ending-condition-binding">
            {node.op === 'exists' ? (
              <>
                <strong>Ищем игрока:</strong>
                <span>{node.var}</span>
              </>
            ) : (
              <>
                <strong>Считаем игроков:</strong>
                <span>{node.var}</span>
              </>
            )}
          </div>

          <DifferentFromField
            node={node}
            scope={scope}
            onChange={update}
          />

          {node.op === 'count' && (
            <div className="ending-condition-fields">
              <Field label="Сравнение количества">
                <select
                  className="ending-condition-select"
                  value={node.comparison}
                  onChange={(event) =>
                    update({
                      comparison: event.target.value,
                    })
                  }
                >
                  {COUNT_COMPARISONS.map((item) => (
                    <option
                      key={item.value}
                      value={item.value}
                    >
                      {item.label}
                    </option>
                  ))}
                </select>
              </Field>

              <Field label="Количество">
                <input
                  className="ending-condition-input"
                  type="number"
                  min="0"
                  max="1000"
                  step="1"
                  value={node.value}
                  onChange={(event) =>
                    update({
                      value:
                        event.target.value === ''
                          ? 0
                          : Number(event.target.value),
                    })
                  }
                />
              </Field>
            </div>
          )}

          <div className="ending-condition-children">
            <strong className="ending-condition-subtitle">
              Условия для найденного игрока
            </strong>

            <ConditionNodeEditor
              node={node.where}
              root={root}
              path={[...path, 'where']}
              scope={nestedScope}
              onChange={onChange}
              depth={depth + 1}
              worldCards={worldCards}
            />
          </div>
        </>
      )}

      {node.op === 'category' && (
        <>
          <div className="ending-condition-fields">
            <Field label="Игрок">
              <select
                className="ending-condition-select"
                value={node.player}
                onChange={(event) =>
                  update({
                    player: event.target.value,
                  })
                }
              >
                {scope.map((item) => (
                  <option
                    key={item.name}
                    value={item.name}
                  >
                    Игрок ({item.name})
                  </option>
                ))}
              </select>
            </Field>

            <Field label="Категория">
              <select
                className="ending-condition-select"
                value={node.category_key}
                onChange={(event) =>
                  update({
                    category_key: event.target.value,
                  })
                }
              >
                {CATEGORY_OPTIONS.map((item) => (
                  <option
                    key={item.value}
                    value={item.value}
                  >
                    {item.label}
                  </option>
                ))}
              </select>
            </Field>
          </div>

          <div className="ending-condition-fields">
            <Field label="Способ сравнения">
              <select
                className="ending-condition-select"
                value={node.comparison}
                onChange={(event) =>
                  updateComparison(event.target.value)
                }
              >
                {comparisonOptions.map((item) => (
                  <option
                    key={item.value}
                    value={item.value}
                  >
                    {item.label}
                  </option>
                ))}
              </select>
            </Field>

            {![
              'is_empty',
              'is_not_empty',
            ].includes(node.comparison) && (
              <Field label="Значение">
                <input
                  className="ending-condition-input"
                  type={
                    NUMBER_COMPARISONS.some(
                      (item) =>
                        item.value === node.comparison,
                    )
                      ? 'number'
                      : 'text'
                  }
                  step="any"
                  value={node.value ?? ''}
                  onChange={(event) => {
                    const value =
                      event.target.type === 'number'
                        ? (
                            event.target.value === ''
                              ? 0
                              : Number(event.target.value)
                          )
                        : event.target.value

                    update({ value })
                  }}
                />
              </Field>
            )}
          </div>

          {NUMBER_COMPARISONS.some(
            (item) => item.value === node.comparison,
          ) && (
            <p className="ending-condition-hint">
              Можно использовать характеристики выживших игроков,
              изменения от ActionCards и историю открытых событий
              и помещений.
            </p>
          )}
        </>
      )}
    </div>
  )
}

export default function EndingConditionEditor({
  condition,
  onChange,
  eventCards = [],
  roomCards = [],
}) {

  const worldCards = [
    ...eventCards.map((card) => ({
      card_type: 'event',
      title: card.title,
    })),

    ...roomCards.map((card) => ({
      card_type: 'room',
      title: card.title,
    })),
  ]

  function addRootCondition(type) {
    const node = createConditionNode(
      type,
      [],
      new Set(),
      worldCards
    )

    onChange(node)
  }

  return (
    <section className="ending-condition-builder">
      <div className="ending-condition-builder-heading">
        <div>
          <strong>Логические условия</strong>
          <p>
            Дополнительные требования к характеристикам
            выживших игроков.
          </p>
        </div>

        {condition && (
          <button
            type="button"
            className="text-button text-button-danger"
            onClick={() => onChange(null)}
          >
            Удалить условия
          </button>
        )}
      </div>

      {condition ? (
        <ConditionNodeEditor
          node={condition}
          root={condition}
          path={[]}
          scope={[]}
          onChange={onChange}
          worldCards={worldCards}
        />
      ) : (
        <Field label="Начать конструирование">
          <select
            className="ending-condition-select"
            value=""
            onChange={(event) =>
              addRootCondition(event.target.value)
            }
          >
            <option value="" disabled>
              Выберите тип условия...
            </option>

            {getAvailableNodeOptions(worldCards).map((option) => (
              <option
                key={option.value}
                value={option.value}
              >
                {option.label}
              </option>
            ))}
          </select>
        </Field>
      )}

      <p className="ending-condition-hint">
        Учитываются только выжившие участники.
        Проверка выполняется по актуальным характеристикам,
        включая изменения, внесённые ActionCards.
      </p>
    </section>
  )
}
