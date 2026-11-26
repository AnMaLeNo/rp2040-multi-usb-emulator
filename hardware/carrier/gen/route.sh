#!/bin/sh
# route.sh -- autoroute build/carrier.dsn -> build/carrier.ses with Freerouting
set -e
JAR=${FREEROUTING_JAR:-$HOME/.local/share/freerouting/freerouting-2.5.0.jar}
cd "$(dirname "$0")/../build"
rm -f carrier.ses
java -Djava.awt.headless=true -jar "$JAR" --gui.enabled=false \
    -de carrier.dsn -do carrier.ses \
    --router.autorouter.max_passes=${PASSES:-60} > fr.log 2>&1
grep -E "stage completed|could not be routed|violation" fr.log | cut -c1-260
awk '/could not be routed/{f=1} f' fr.log | grep -E "^ +(Net|- )" | head -40
ls -la carrier.ses
