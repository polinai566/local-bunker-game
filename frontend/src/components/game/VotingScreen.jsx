import {
  GamePanel,
  GamePhaseHeader,
  ApocalypseDetails,
  ConnectionWarning,
  ActionError,
  EliminatedPlayers,
  CharacterCardFields,
  CharacterCardDetails,
} from './GameShared.jsx'
import WorldCardHistory from './WorldCardHistory.jsx'

function VoteResultsList({ voteResults, highestVoteCount }) {
  return (
    <ul className="vote-results-list">
      {voteResults.map((result) => (
        <li
          className={`vote-result-row ${
            result.vote_count === highestVoteCount
              ? 'is-leading'
              : ''
          }`}
          key={result.player_id}
        >
          <span>{result.player_name}</span>
          <strong>
            {result.vote_count}{' '}
            {result.vote_count === 1 ? 'голос' : 'голосов'}
          </strong>
        </li>
      ))}
    </ul>
  )
}

export default function VotingScreen({
  lobby,
  connectionError,
  gameActionError,
  activeVotingPlayers,
  currentPlayerIsEliminated,
  voteResults,
  highestVoteCount,
  hasVoteTie,
  leadingVoteCandidates,
  startingRunoffVoting,
  onStartRunoffVoting,
  tieBreakPlayerId,
  onTieBreakPlayerIdChange,
  resolvingVoting,
  revealingVotingResults,
  onRevealVotingResults,
  selectedVoteTargetId,
  onSelectedVoteTargetIdChange,
  submittingVote,
  onCastVote,
  onResolveVoting,
  onToggleWorldCardVisibility,
  updatingWorldCardKey,
}) {
  const resultsRevealed = lobby.voting_results_revealed

  return (
    <GamePanel>
      <GamePhaseHeader
        lobby={lobby}
        title="Голосование"
        subtitle={`Раунд ${lobby.current_round}`}
      />

      <ApocalypseDetails text={lobby.apocalypse_text} />

      <WorldCardHistory
        cards={lobby.opened_world_cards || []}
        isHost={lobby.current_player_is_host}
        onToggleVisibility={onToggleWorldCardVisibility}
        updatingCardKey={updatingWorldCardKey}
      />

      {lobby.current_player_is_host ? (
        <section>
          <h2>Карточки персонажей</h2>
            
          <div className="card-list">
            {(lobby.character_assignments || []).map((assignment) => (
              <details
                className="character-card"
                key={assignment.player_name}
              >
                <summary>
                  {assignment.player_name} — {assignment.character_card.label}
                </summary>
            
                <div className="card-details">
                  <CharacterCardFields card={assignment.character_card} />
                </div>
              </details>
            ))}
          </div>
        </section>
      ) : lobby.character_card ? (
        <section>
          <h2>Ваш персонаж</h2>
          <CharacterCardDetails card={lobby.character_card} />
        </section>
      ) : null}

      <ConnectionWarning message={connectionError} />
      <ActionError message={gameActionError} />

      <div className="voting-progress">
        <span>
          {lobby.voting_attempt === 2
            ? 'Повторное голосование — выбор только между лидерами'
            : 'Получено голосов'}
        </span>
        <strong>
          {lobby.votes_submitted} из {lobby.votes_required}
        </strong>
      </div>

      {lobby.current_player_is_host ? (
        <>
          <section>
            <h2>Промежуточные результаты</h2>
            <p className="muted">
              Эти результаты видны только ведущему до объявления.
            </p>

            <VoteResultsList
              voteResults={voteResults}
              highestVoteCount={highestVoteCount}
            />
          </section>

          {!resultsRevealed ? (
            <section>
              {lobby.voting_complete ? (
                <>
                  <div className="lobby-waiting">
                    Все участники проголосовали.
                    Теперь можно объявить результаты.
                  </div>

                  <button
                    type="button"
                    className="button button-primary button-full"
                    onClick={() => onRevealVotingResults(false)}
                    disabled={revealingVotingResults}
                  >
                    {revealingVotingResults
                      ? 'Объявляем...'
                      : 'Раскрыть результаты всем'}
                  </button>
                </>
              ) : (
                <>
                  <div className="lobby-waiting">
                    Ожидаем голосов остальных участников.
                  </div>

                  <button
                    type="button"
                    className="button button-secondary button-full"
                    onClick={() => onRevealVotingResults(true)}
                    disabled={revealingVotingResults}
                  >
                    {revealingVotingResults
                      ? 'Завершаем...'
                      : 'Завершить голосование досрочно'}
                  </button>
                </>
              )}
            </section>
          ) : (
            <section>
              <h2>Результаты объявлены</h2>

              {hasVoteTie && (
                <>
                  <div className="vote-select-group">
                    <label htmlFor="tie-break-player">
                      {lobby.voting_attempt === 1
                        ? 'Ничья. Кого исключить?'
                        : 'Повторная ничья. Кого исключить?'}
                    </label>

                    <select
                      id="tie-break-player"
                      className="voting-select"
                      value={tieBreakPlayerId}
                      onChange={(event) =>
                        onTieBreakPlayerIdChange(event.target.value)
                      }
                    >
                      <option value="">
                        Выберите игрока
                      </option>

                      {leadingVoteCandidates.map((candidate) => (
                        <option
                          key={candidate.player_id}
                          value={candidate.player_id}
                        >
                          {candidate.player_name}
                        </option>
                      ))}
                    </select>

                    <p className="field-hint">
                      {lobby.voting_attempt === 1
                        ? 'Можно самостоятельно выбрать лидера или запустить повторное голосование между ними.'
                        : 'Повторное голосование снова закончилось ничьей. Выберите одного из лидеров или пропустите исключение.'}
                    </p>
                  </div>

                  {lobby.voting_attempt === 1 &&
                    lobby.runoff_available && (
                      <button
                        type="button"
                        className="button button-secondary button-full"
                        onClick={onStartRunoffVoting}
                        disabled={
                          startingRunoffVoting || resolvingVoting
                        }
                      >
                        {startingRunoffVoting
                          ? 'Запускаем повторное голосование...'
                          : 'Провести повторное голосование между лидерами'}
                      </button>
                    )}
                </>
              )}

              {highestVoteCount === 0 && (
                <p className="field-hint">
                  Никто не проголосовал. Исключить игрока
                  по результатам этого голосования нельзя.
                </p>
              )}

              <button
                type="button"
                className="button button-primary button-full"
                onClick={() => onResolveVoting('eliminate')}
                disabled={
                  resolvingVoting ||
                  highestVoteCount === 0 ||
                  (hasVoteTie && !tieBreakPlayerId)
                }
              >
                Подтвердить выбывание
              </button>

              <button
                type="button"
                className="button button-secondary button-full"
                onClick={() => onResolveVoting('keep')}
                disabled={resolvingVoting}
              >
                Не исключать никого и продолжить игру
              </button>
            </section>
          )}
        </>
      ) : (
        <>
          {currentPlayerIsEliminated ? (
            <div className="lobby-waiting">
              Вы уже выбыли и больше не голосуете.
            </div>
          ) : resultsRevealed ? (
            <div className="lobby-waiting">
              Голосование завершено. Ожидайте решения ведущего.
            </div>
          ) : lobby.current_player_has_voted ? (
            <div className="lobby-waiting">
              Ваш голос принят. Изменить его нельзя.
              Ожидайте остальных участников.
            </div>
          ) : (
            <section>
              <h2>Кого исключить из бункера?</h2>

              <p className="muted">
                {lobby.voting_attempt === 2
                  ? 'Выберите одного из лидеров первого голосования. После отправки изменить голос будет нельзя.'
                  : 'Выберите одного участника. После отправки изменить голос будет нельзя.'}
              </p>

              <div className="voting-target-grid">
                {activeVotingPlayers
                  .filter(
                    (player) =>
                      player.name !== lobby.current_player_name &&
                      (lobby.allowed_vote_target_ids || []).includes(
                        player.id,
                      ),
                  )
                  .map((player) => (
                    <label
                      className={`voting-target-option ${
                        selectedVoteTargetId === String(player.id)
                          ? 'is-selected'
                          : ''
                      }`}
                      key={player.id}
                    >
                      <input
                        type="radio"
                        name="vote-target"
                        value={player.id}
                        checked={
                          selectedVoteTargetId === String(player.id)
                        }
                        onChange={(event) =>
                          onSelectedVoteTargetIdChange(event.target.value)
                        }
                      />

                      <div className="voting-target-content">
                        <strong className="voting-target-name">
                          {player.name}
                        </strong>

                        {player.character_card_label && (
                          <p className="muted">
                            {player.character_card_label}
                          </p>
                        )}

                        {player.revealed_fields.length > 0 ? (
                          <div className="voting-target-details">
                            {player.revealed_fields.map((field) => (
                              <p key={field.key}>
                                <strong>{field.label}:</strong>{' '}
                                {field.value}
                              </p>
                            ))}
                          </div>
                        ) : (
                          <p className="muted">
                            Пока нет раскрытых характеристик.
                          </p>
                        )}
                      </div>
                    </label>
                  ))}
              </div>

              <button
                type="button"
                className="button button-primary button-full"
                onClick={onCastVote}
                disabled={!selectedVoteTargetId || submittingVote}
              >
                {submittingVote
                  ? 'Отправляем голос...'
                  : 'Подтвердить голос'}
              </button>
            </section>
          )}

          {resultsRevealed && (
            <section>
              <h2>Результаты голосования</h2>

              <VoteResultsList
                voteResults={voteResults}
                highestVoteCount={highestVoteCount}
              />
            </section>
          )}
        </>
      )}

      <EliminatedPlayers players={lobby.players} />
    </GamePanel>
  )
}
