# Truco/Poker — PRD

## Original problem statement (PT-BR)
Crie um aplicativo de jogatina de poker e truco dentro da plataforma, com dinheiro fictício adicionado e extraído por um promotor externo. App para jogar com amigos e familiares. Seguro, com dealer e embaralhamento automático. Próximo ao app Truco Vamos.
Follow-ups: único promotor = emersonmegane77@gmail.com; torneios (poker com rebuy/add-on e truco mata-mata) com valores definidos pelo promotor; publicar nas lojas com nome "Truco/Poker".

## User choices
Google login (Emergent) · only real-time multiplayer (private rooms by code) · Truco Paulista + Mineiro · Texas Hold'em + Omaha PL · promoter panel with history · prize split defined at creation · prize = entries + optional promoter bonus · "bem seguro".

## Architecture
- Backend FastAPI + MongoDB: server.py (auth, wallet ledger, promoter, rooms, tournaments, background sweeper), truco.py, poker.py (server-authoritative engines, CSPRNG shuffle, hidden cards, turn timeouts).
- Promoter fixed by env PROMOTER_EMAILS (enforced on every request + startup).
- Frontend Expo Router: login, tabs (Jogar, Torneios, Carteira, Perfil), room/[code] (truco/poker tables), promoter, tournament/new, tournament/[tid]. Real-time via 1s polling.

## Implemented (Dec 2026)
- MVP: login, wallet/ledger, promoter credit/debit, truco 2/4 players with truco/seis/nove/doze, poker cash tables with side pots, auto dealer.
- Iteration 2-3: sole promoter, tournaments (poker single table ≤6 with blind levels, rebuy, add-on; truco knockout 1x1/2x2 with byes), payouts by %, background dealer sweeper, ranking fixes, UI fixes. 35/35 backend tests pass.
- App display name "Truco/Poker".
- Share shortcut: lobby header icon + profile "Compartilhar o app"; room/tournament shares include app link (EXPO_PUBLIC_SHARE_URL).
- Table chat: text, 14 quick emojis, quick phrases per game, floating bubbles, unread badge; offensive-word filter (moderation.py: accents/leet/spaced-out evasions), 1 msg/s rate limit, seated players only. Truco spectators see the table read-only.
- Download page for shared links: /api/baixar (PT-BR, Android/iPhone buttons from env ANDROID_DOWNLOAD_URL / IOS_DOWNLOAD_URL, else Expo Go store links). /api/app short link redirects to APK (if set) or "/".
- House fee (rake) 1%: poker cash = floor(1% of contested pot) per hand (uncalled chips returned first, never raked); truco cash = floor(1% of match pot). Credited to the promoter wallet (ledger kind "rake"). Tournaments have no rake. Constant RAKE_PERCENT in server.py.
- Web version: Expo web export in backend/web_dist served by backend catch-all at the domain root, so the shared link https://truco-poker.emergent.host opens the game in the browser with Google sign-in. RE-EXPORT after frontend changes: `cd /app/frontend && EXPO_PUBLIC_BACKEND_URL= npx expo export --platform web --output-dir /app/backend/web_dist`.

## Backlog
- P1: WebSocket real-time; chat/emotes at table; multi-table poker tournaments (>6).
- P2: Mão de onze decision, truco "encoberta"; tournament scheduling; stats/ranking.
