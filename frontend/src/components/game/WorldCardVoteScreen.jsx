import { useState } from 'react'

import {
  GamePanel,
  GamePhaseHeader,
  ApocalypseDetails,
  ConnectionWarning,
  ActionError,
  EliminatedPlayers,
} from './GameShared.jsx'

import WorldCardHistory from './WorldCardHistory.jsx'

export default function WorldCardVoteScreen({
  lobby,
  currentPlayerIsEliminated,
  connectionError,
  gameActionError,
  submitting,
  skipping,
  onVote,
  onSkip,
  onToggleWorldCardVisibility,
  updatingWorldCardKey,
}) {
  const proposal = lobby.world_card_proposal
  const [selectedCardId, setSelectedCardId] = useState('')

  const typeLabel =
    proposal.card_type === 'event'
      ? 'Событие'
      : 'Помещение'

  return (
    <GamePanel>
      <GamePhaseHeader
        lobby={lobby}
        title="Выбор следующей карты"
        subtitle={`${typeLabel} · перед раундом ${proposal.target_round}`}
      />

      <ApocalypseDetails text={lobby.apocalypse_text} />

      <ConnectionWarning message={connectionError} />
      <ActionError message={gameActionError} />

      <div className="voting-progress">
        <span>Голоса выбывших</span>
        <strong>
          {proposal.votes_submitted} из {proposal.votes_required}
        </strong>
      </div>

      {currentPlayerIsEliminated ? (
        proposal.current_player_has_voted ? (
          <div className="lobby-waiting">
            Ваш голос принят. Ожидаем остальных выбывших игроков.
          </div>
        ) : (
          <section>
            <h2>Выберите один вариант</h2>

            <p className="muted">
              Доступны только названия. Описание выбранной карты
              появится всем участникам после завершения голосования.
              Изменить голос после отправки нельзя.
            </p>

            <div className="voting-target-grid">
              {proposal.options.map((option) => (
                <label
                  className={`voting-target-option ${
                    selectedCardId === String(option.id)
                      ? 'is-selected'
                      : ''
                  }`}
                  key={option.id}
                >
                  <input
                    type="radio"
                    name="world-card-vote"
                    value={option.id}
                    checked={selectedCardId === String(option.id)}
                    onChange={(event) =>
                      setSelectedCardId(event.target.value)
                    }
                  />

                  <div className="voting-target-content">
                    <strong className="voting-target-name">
                      {option.title}
                    </strong>
                  </div>
                </label>
              ))}
            </div>

            <button
              type="button"
              className="button button-primary button-full"
              disabled={!selectedCardId || submitting}
              onClick={() => onVote(Number(selectedCardId))}
            >
              {submitting
                ? 'Отправляем голос...'
                : 'Подтвердить выбор'}
            </button>
          </section>
        )
      ) : lobby.current_player_is_host ? (
        <>
          <div className="lobby-waiting">
            Выбывшие игроки выбирают следующую карту.
          </div>

          <button
            type="button"
            className="button button-secondary button-full"
            onClick={onSkip}
            disabled={skipping}
          >
            {skipping
              ? 'Пропускаем голосование...'
              : 'Пропустить голосование'}
          </button>
        </>
      ) : (
        <div className="lobby-waiting">
          Вы продолжаете игру. Сейчас выбывшие игроки выбирают следующую карту.
        </div>
      )}

      <EliminatedPlayers players={lobby.players} />

      <WorldCardHistory
        cards={lobby.opened_world_cards || []}
        isHost={lobby.current_player_is_host}
        onToggleVisibility={onToggleWorldCardVisibility}
        updatingCardKey={updatingWorldCardKey}
      />
    </GamePanel>
  )
}
