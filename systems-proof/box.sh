#!/bin/sh
# Sandbox claims that are easiest to show with the normal tools. box.sh veth | pivot. Needs no root.
case "$1" in
veth)
  exec unshare -Urn --kill-child -pf --mount-proc sh -c '
    unshare -n sleep 8 & p=$!; sleep 0.4
    ip link add va type veth peer name vb netns $p && ip addr add 10.9.0.1/24 dev va && ip link set va up || exit 2
    nsenter -t $p -n ip addr add 10.9.0.2/24 dev vb
    if ping -c1 -W1 10.9.0.2 >/dev/null 2>&1; then echo "control FAILED: ping worked with the far end down"; exit 1; fi
    nsenter -t $p -n ip link set vb up; sleep 0.3
    ping -c1 -W2 10.9.0.2 >/dev/null 2>&1 || { echo "claim FAILED: no ping across the veth pair"; exit 1; }
    echo "a veth pair joined two network namespaces: no ping with the far end down, ping works with it up"' ;;
pivot)
  d=$(mktemp -d) || exit 2
  unshare -Urm sh -c '
    mkdir "$1/old"
    if pivot_root "$1" "$1/old" 2>/dev/null; then echo "control FAILED: a plain directory was accepted"; exit 1; fi
    rmdir "$1/old"; mount -t tmpfs t "$1" && mkdir "$1/old" && cd "$1" && pivot_root . old || { echo "claim FAILED"; exit 1; }
    cd /; set -- /*
    [ "$*" = /old ] && echo "pivot_root refused a plain directory, accepted a mount point, and / then held only: $*"' sh "$d"
  r=$?; rmdir "$d"; exit $r ;;
*) exit 2 ;;
esac
