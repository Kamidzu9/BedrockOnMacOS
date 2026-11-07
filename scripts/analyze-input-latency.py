#!/usr/bin/env python3
"""Summarize repeated automated trials without pooling trials into fake replicates."""
import argparse
import json
from pathlib import Path
import statistics


def median_metric(rows, metric, statistic):
    values = [row[metric][statistic] for row in rows if statistic in row[metric]]
    return statistics.median(values) if values else None


def number(value):
    return f'{value:.2f}' if value is not None else 'unavailable'


def report(directory):
    rows = json.loads((directory/'summary.json').read_text())
    lines = ['# Automated presentation latency comparison', '',
             f'{len(rows)} trials. Values below are medians of trial-level statistics; times are milliseconds.', '',
             'The workload is a small D3D11 clear-only swapchain. Synthetic messages are posted directly to its window; they bypass hardware, AppKit and GameInput. Metal presentation age uses the drawable’s system presentation timestamp. These are not Minecraft or physical input-to-photon results.', '',
             '| Renderer | VSync | Drawables | Trials | FPS | Presentation mean | Presentation p95 | Frame interval p95 | Synthetic queue-to-Present-return p95 |',
             '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    groups = sorted({(r['backend'], r['vsync'], r['drawables']) for r in rows})
    for backend, vsync, count in groups:
        group = [r for r in rows if (r['backend'],r['vsync'],r['drawables'])==(backend,vsync,count)]
        values = [statistics.median(r['fps'] for r in group),
                  median_metric(group,'acquireToPresentationMs','mean'),
                  median_metric(group,'acquireToPresentationMs','p95'),
                  median_metric(group,'frameIntervalMs','p95'),
                  median_metric(group,'syntheticQueueToPresentReturnMs','p95')]
        lines.append(f'| {backend} | {"on" if vsync else "off"} | {count} | {len(group)} | '+' | '.join(map(number,values))+' |')
    lines += ['', '## Paired differences', '',
              'Positive presentation differences mean two drawables presented sooner. Pairs match renderer, VSync and repetition. These ranges describe the measured trials, not confidence intervals.', '',
              '| Renderer | VSync | Pairs | Mean-age reduction, median | Reduction range |',
              '| --- | --- | ---: | ---: | --- |']
    for backend, vsync in sorted({(r['backend'],r['vsync']) for r in rows}):
        differences=[]
        for repeat in sorted({r['repeat'] for r in rows}):
            pair={r['drawables']:r for r in rows if (r['backend'],r['vsync'],r['repeat'])==(backend,vsync,repeat)}
            if all(c in pair and 'mean' in pair[c]['acquireToPresentationMs'] for c in (2,3)):
                differences.append(pair[3]['acquireToPresentationMs']['mean']-pair[2]['acquireToPresentationMs']['mean'])
        if differences:
            lines.append(f'| {backend} | {"on" if vsync else "off"} | {len(differences)} | {number(statistics.median(differences))} | {number(min(differences))}–{number(max(differences))} |')
    lines += ['', '## Limits', '',
              '- No physical mouse/keyboard injection or optical measurement; existing manual traces cover AppKit delivery separately.',
              '- A drawable with no valid nonzero presentation timestamp is excluded. Counts and all raw samples are retained.',
              '- Presentation samples trim an initial sample count, not a precise time window. Queue and frame samples exclude the probe’s warmup.',
              '- Background activity, compositor behavior and thermal state are uncontrolled. Alternating trial order reduces order bias.',
              '- This low-load benchmark does not establish GPU-heavy performance or Minecraft gameplay improvement.',
              '- Rosetta GPTK 4 uses Metal 4 here; GPTK 3 and DXMT use their selected stacks. FEX is not covered by this runner.', '']
    destination=directory/'report.md'
    destination.write_text('\n'.join(lines))
    return destination


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    print(report(parser.parse_args().directory))
