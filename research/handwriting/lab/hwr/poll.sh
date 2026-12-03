#!/bin/bash
# usage: poll.sh <stop_when_pages_ge> <max_iterations>
R=~/Developer/hwr-research; L=$R/lab; ID=f58ea26b-1c2d-40e5-94f2-70a0fa0aba8f
X=/home/root/.local/share/remarkable/xochitl; S=$L/snap; mkdir -p $S
STOP=${1:-1}; MAX=${2:-13}
for i in $(seq 1 $MAX); do
  T=$(date -u +%Y-%m-%dT%H:%M:%SZ); TS=$(date -u +%H%M)
  rm -f $S/db.tmp
  if scp -q -o ConnectTimeout=8 -o BatchMode=yes root@10.11.99.1:$X/rm-search-index.db $S/db.tmp 2>/dev/null; then
    WAL=$(ssh -o ConnectTimeout=8 root@10.11.99.1 "ls $X/rm-search-index.db-wal 2>/dev/null")
    [ -n "$WAL" ] && scp -q root@10.11.99.1:$X/rm-search-index.db-wal $S/db.tmp-wal
    MT=$(ssh -o ConnectTimeout=8 root@10.11.99.1 "ls -la --full-time $X/rm-search-index.db | awk '{print \$6\" \"\$7\" \"\$8}'")
    N=$(sqlite3 -readonly $S/db.tmp "select count(distinct pageId) from search where entryId='$ID'")
    G=$(sqlite3 -readonly $S/db.tmp "select group_concat(id||':'||value) from generation")
    TOT=$(sqlite3 -readonly $S/db.tmp "select count(*) from search")
    XP=$(ssh -o ConnectTimeout=8 root@10.11.99.1 pidof xochitl)
    echo "$T lab_pages_indexed=$N generation=$G db_mtime=$MT total_rows=$TOT wal=${WAL:+yes} xochitl_pid=$XP" >> $L/latency.log
    cp $S/db.tmp $S/db-$TS.db
    if [ "$N" -gt 0 ]; then
      sqlite3 -readonly $S/db.tmp "select pageId, length(handwrittenText) from search where entryId='$ID'" > $L/lab-pages-$TS.txt
      { echo "== $T =="; sqlite3 -readonly $S/db.tmp "select '--- page '||pageId||char(10)||coalesce(handwrittenText,'') from search where entryId='$ID'"; } > $L/hwr-lab-text.txt
    fi
  else
    echo "$T tablet_unreachable" >> $L/latency.log
  fi
  ssh -o ConnectTimeout=8 root@10.11.99.1 'journalctl -u xochitl --since "2026-12-02 21:30:00" --no-pager | grep -iE "rm.search|indexretriev|indexsettings|indexupdater|sqliteindex|recognizer|delta|generation|SearchIndex|hws|xofm.modules.search"' > $L/journal-since-0430.txt.new 2>/dev/null && mv $L/journal-since-0430.txt.new $L/journal-since-0430.txt
  if [ "${N:-0}" -ge "$STOP" ]; then echo "STOP: $N pages at $T"; exit 0; fi
  [ $i -lt $MAX ] && sleep 600
done
echo "done after $MAX checks"
