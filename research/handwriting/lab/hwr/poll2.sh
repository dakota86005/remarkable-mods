#!/bin/bash
# poll every 5 min (max N iterations); exit when generation changes
L=~/Developer/hwr-research/lab; S=$L/snap; X=/home/root/.local/share/remarkable/xochitl; ID=f58ea26b-1c2d-40e5-94f2-70a0fa0aba8f
PREV=${1:-$S/db-pre-edit.db}; MAX=${2:-24}
G0=$(sqlite3 "file:$PREV?mode=ro&immutable=1" "select value from generation")
for i in $(seq 1 $MAX); do
  T=$(date -u +%Y-%m-%dT%H:%M:%SZ); TS=$(date -u +%H%M%S)
  if scp -q -o ConnectTimeout=8 -o BatchMode=yes root@10.11.99.1:$X/rm-search-index.db $S/cur.db 2>/dev/null; then
    G=$(sqlite3 "file:$S/cur.db?mode=ro&immutable=1" "select value from generation")
    MT=$(ssh -o ConnectTimeout=8 root@10.11.99.1 "ls -la --full-time $X/rm-search-index.db | awk '{print \$6\" \"\$7\" \"\$8}'; pidof xochitl; ls $X/$ID/ | wc -l; grep -o '\"visibleName\": *\"[^\"]*\"' $X/$ID.metadata" | tr '\n' ' ')
    N=$(sqlite3 "file:$S/cur.db?mode=ro&immutable=1" "select count(*) from search")
    echo "$T generation=$G rows=$N tablet[db_mtime pid rmfiles name]=$MT" >> $L/latency2.log
    # snapshot doc files whenever the .content changed
    ssh root@10.11.99.1 "cd $X && tar cf - $ID.content $ID.metadata $ID 2>/dev/null" > $S/doc-cur.tar
    if ! cmp -s $S/doc-cur.tar $S/doc-last.tar; then mkdir -p $S/doc-$TS && tar xf $S/doc-cur.tar -C $S/doc-$TS && cp $S/doc-cur.tar $S/doc-last.tar; echo "$T doc files changed -> snap/doc-$TS" >> $L/latency2.log; fi
    if [ "$G" != "$G0" ]; then cp $S/cur.db $S/db-$TS.db; echo "CHANGED $T $S/db-$TS.db"; exit 0; fi
  else echo "$T tablet_unreachable" >> $L/latency2.log; fi
  [ $i -lt $MAX ] && sleep 300
done
echo "no change after $MAX checks"
