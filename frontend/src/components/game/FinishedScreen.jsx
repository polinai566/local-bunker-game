import {
  GamePanel,
  ApocalypseDetails,
} from './GameShared.jsx'

export default function FinishedScreen({ lobby }) {
  const survivors = lobby.players.filter(
    (player) => !player.is_eliminated,
  )

  const eliminated = lobby.players.filter(
    (player) => player.is_eliminated,
  )

  return (
    <GamePanel>
      <div>
        <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
        <h1>Игра завершена</h1>
        <p className="muted">
          Код игры: {lobby.code}
        </p>
      </div>

      <ApocalypseDetails text={lobby.apocalypse_text} />

      <section>
        <h2>Итог игры</h2>

        <div className="game-ending-text">
          {lobby.ending_text ||
            'Игра была завершена без заданного текста концовки.'}
        </div>
      </section>

      <section>
        <h2>Остались в бункере</h2>

        <ul className="lobby-player-list">
          {survivors.map((player) => (
            <li className="lobby-player" key={player.id}>
              <span>{player.name}</span>
              <strong>
                {player.character_card_label || 'Персонаж'}
              </strong>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h2>Выбыли</h2>

        {eliminated.length > 0 ? (
          <ul className="lobby-player-list">
            {eliminated.map((player) => (
              <li
                className="lobby-player is-eliminated"
                key={player.id}
              >
                <span>{player.name}</span>
                <span className="card-id">
                  Раунд {player.eliminated_round}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Никто не выбыл.</p>
        )}
      </section>
    </GamePanel>
  )
}
