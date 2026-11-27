#!/bin/sh
# Research Pods Claude Code hook: forward one event to the opted-in runtime collector.
# Quiet without RESEARCH_PODS_POD; only absolute PATH entries are searched.
# Never writes stdout and never exits 2, which Claude Code treats as blocking.
[ -n "${RESEARCH_PODS_POD-}" ] || exit 0
runtime=${RESEARCH_PODS_EXECUTABLE-}
if [ -z "$runtime" ]; then
    set -f
    IFS=:
    for entry in ${PATH-}; do
        case $entry in
            /*) if [ -f "$entry/research-pods" ] && [ -x "$entry/research-pods" ]; then
                    runtime=$entry/research-pods
                    break
                fi ;;
        esac
    done
    unset IFS
    set +f
    [ -n "$runtime" ] || { echo "Research Pods hook unavailable: runtime_not_found" >&2; exit 1; }
fi
case $runtime in
    /*) ;;
    *) echo "Research Pods hook unavailable: runtime_not_absolute" >&2; exit 1 ;;
esac
if [ ! -f "$runtime" ] || [ ! -x "$runtime" ]; then
    echo "Research Pods hook unavailable: runtime_not_executable" >&2
    exit 1
fi
"$runtime" dashboard hook claude >/dev/null || exit 1
exit 0
