import {
  GamePanel,
  ApocalypseDetails,
  ConnectionWarning,
} from './GameShared.jsx'

export default function UnknownPhaseScreen({
  lobby,
  connectionError,
}) {
  return (
    <GamePanel>
      <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>

      <h1>
        {lobby.current_phase === 'finished'
          ? 'Игра завершена'
          : 'Игра продолжается'}
      </h1>

      <p className="muted">
        Код игры: {lobby.code}
      </p>

      <p className="muted">
        Текущий раунд: {lobby.current_round}
      </p>

      <ApocalypseDetails text={lobby.apocalypse_text} />

      <p className="lobby-waiting">
        Экран этой фазы пока не реализован.
      </p>

      <ConnectionWarning message={connectionError} />
    </GamePanel>
  )
}
