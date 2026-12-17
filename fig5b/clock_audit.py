"""5 May MOSAiC timing audit. Run with H pointing to the field replay NPZ.

Active means elapsed time inside the six selected near-20 m intervals, including
any stationary fixes. Gaps are excluded intervals, not evidence of stops.
The constant-speed model follows horizontal polylines with straight, sonar-off
links across gaps. Actual paths across gaps are unknown. No launch or recovery
time is added. The full 19380 s window in grid.py is a separate reference.
"""
import json
import os
from pathlib import Path

import numpy as np

from field_replay import segments
from sonar import RATE

D = Path(os.environ['D'])
OUTPUTS = D / 'outputs'
START = np.datetime64('2020-05-05T07:35:00')
SECOND = np.timedelta64(1, 's')
SPEED = 0.72


def compare(groups, active):
    """Each group contains seconds from START and an Nx3 position array."""
    rows = []
    previous = None
    for tm, xyz in groups:
        xy = xyz[:, :2]
        length = float(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum())
        gap = link = 0.
        if previous is not None:
            gap = float(tm[0] - previous[0])
            link = float(np.linalg.norm(xy[0] - previous[1]))
        rows.append(dict(start_s=float(tm[0]), last_s=float(tm[-1]),
                         span_s=float(tm[-1]-tm[0]), distance_m=length,
                         preceding_gap_s=gap, preceding_link_m=link))
        previous = tm[-1], xy[-1]
    elapsed = rows[-1]['last_s'] - rows[0]['start_s']
    survey = sum(r['distance_m'] for r in rows)
    links = sum(r['preceding_link_m'] for r in rows)
    span = sum(r['span_s'] for r in rows)
    constant = (survey + links) / SPEED
    return dict(segments=rows, field_elapsed_s=elapsed, field_active_s=active,
                field_breaks_s=elapsed-active, segment_spans_s=span,
                endpoint_gaps_s=elapsed-span, survey_m=survey, links_m=links,
                distance_m=survey+links, constant_active_s=survey/SPEED,
                constant_links_s=links/SPEED, constant_elapsed_s=constant,
                active_saved_s=active-survey/SPEED, elapsed_saved_s=elapsed-constant,
                elapsed_saved_pct=100*(elapsed-constant)/elapsed)


def main():
    with np.load(os.environ['H']) as h:
        t, xyz, use = h['t'], h['track'], h['use']
    with np.load(OUTPUTS / 'record.npz') as record:
        tm, track = record['tm'], record['track']
    groups = list(segments(t, use))
    cuts = np.flatnonzero(np.diff(tm) > 1) + 1
    if len(groups) != 6 or len(cuts) != 5:
        raise ValueError('Expected six survey intervals')
    fixes = [((t[g]-START)/SECOND, xyz[g]) for g in groups]
    pings = list(zip(np.split(tm, cuts), np.split(track, cuts)))
    for (seconds, positions), (clock, path) in zip(fixes, pings):
        # grid.history and field_replay.ping_poses exclude the end fix and
        # retain only complete ping triples. Interpolation can cut corners.
        local = np.arange(0, len(seconds)-1, 1/RATE)
        local = local[:len(local)//3*3]
        np.testing.assert_array_equal(clock, seconds[0]+local)
        expected = np.column_stack([np.interp(local, np.arange(len(seconds)), c)
                                    for c in positions[:, :3].T])
        np.testing.assert_allclose(path, expected, rtol=0, atol=1e-9)

    field = compare(fixes, sum(len(g)-1 for g in groups))
    # grid.py reports sample count / RATE, one period longer than each
    # first-to-last ping span. Its residual breaks differ from endpoint gaps.
    replay = compare(pings, len(tm)/RATE)
    saved = json.loads((OUTPUTS / 'constant.json').read_text())
    for key, value in [('end_s', replay['constant_elapsed_s']),
                       ('distance_m', replay['distance_m']), ('links_m', replay['links_m'])]:
        np.testing.assert_allclose(value, saved[key], rtol=0, atol=1e-6)
    delta = {key: replay[key]-field[key] for key in field if key != 'segments'}
    result = dict(assumptions=__doc__, origin=str(START), full_window_s=19380,
                  speed_mps=SPEED, rate_hz=RATE, ping_count=len(tm),
                  ping_timing='End excluded, complete triples only. Active = count / rate. '
                              'Breaks = elapsed minus active. Endpoint gaps use last ping.',
                  fixes=field, pings=replay, pings_minus_fixes=delta)
    (D / 'clock_audit.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
