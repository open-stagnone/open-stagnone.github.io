#!/usr/bin/env bash
# Pubblica i file preparati da aggiorna_temperatura.py. Lo usa solo GitHub, vedi .github/workflows/temperatura.yml.
#
#     pubblica_temperatura.sh CARTELLA      la cartella con i file cambiati, con gli stessi percorsi del deposito

set -euo pipefail

novita=$1
sito=${SITO:-https://open-stagnone.github.io}
attesa=${ATTESA:-20} # secondi fra una prova e l'altra

# Il lavoro automatico può toccare soltanto questi file.
permessi='^dati/(temperatura/[a-z_]+\.(csv|json|geojson|nc|bin\.gz)|temperatura_[a-z_]+\.(bin\.gz|webp)|geotiff/temperatura_[a-z_]+\.tif|catalogo\.csv|strati\.json|percorsi\.json|toponimi\.geojson)$'
estranei=$(cd "$novita" && find . -type f -o -type l | sed 's|^\./||' | grep -Ev "$permessi" || true)
if [ -n "$estranei" ]; then
  echo "::error::File che il lavoro automatico non deve toccare: $estranei"
  exit 1
fi

cp -R "$novita/dati" .
git add --all dati
if git diff --cached --quiet; then
  echo 'Niente di nuovo da pubblicare.'
  exit 0
fi
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
git commit --quiet --message "${MESSAGGIO:-Temperatura: archivio controllato}"
# Se nel frattempo il deposito è cambiato, l'invio viene rifiutato e il lavoro si ferma: vale quello che c'è già.
git push origin "HEAD:${GITHUB_REF_NAME:-main}"

atteso=$(sha256sum < dati/temperatura/serie.json)
for prova in $(seq 1 30); do
  sleep "$attesa"
  # Di solito Pages parte da solo. La documentazione di GitHub però non lo garantisce per le modifiche fatte da un lavoro
  # automatico: se dopo due minuti il sito è ancora fermo, glielo si chiede.
  if [ "$prova" = 6 ]; then
    gh api --method POST "repos/$GITHUB_REPOSITORY/pages/builds" --silent
  fi
  visto=$(curl -fsS "$sito/dati/temperatura/serie.json?prova=$prova-$RANDOM" | sha256sum || true)
  if [ "$visto" = "$atteso" ]; then
    echo 'Il sito mostra i dati nuovi.'
    exit 0
  fi
done
echo '::error::I file sono salvati nel deposito, ma il sito non li mostra ancora.'
exit 1
