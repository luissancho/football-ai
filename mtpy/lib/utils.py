import numpy as np
import pandas as pd

import matplotlib.colors as mcolors
from PIL import Image

from ..models import football as models
from . import reference
from ..core.utils.helpers import (
    format_number,
    is_array,
    is_empty,
    is_number,
    to_pandas
)
from ..core.utils.dataviz import (
    adjust_figure,
    build_color_cat_map,
    build_color_seq_map,
    colors,
    create_figure,
    get_color,
    get_df_styler,
    get_params,
    get_text_color,
    palette,
    plot_figure,
    plot_series,
    print_styler,
    set_cat_locator,
    set_note,
    set_title,
    table_styles
)


def get_team_id(name, ckey=None):
    if len(name) <= 3 and ckey is not None:
        cteams = get_competitions_teams(ckey)
        name = cteams.set_index('code').name.loc[name.upper()]

    return models.Teams().get_var(query={
        'columns': ['id'],
        'filters': [
            "t.name = '{}'".format(name)
        ]
    })


def get_competition_ids(ckey=None):
    ckey = ckey or []
    if is_number(ckey):
        return ckey

    filters = []
    if len(ckey) > 0 and ckey[0] is not None:
        filters.append(
            "t.tournament = '{}'".format(ckey[0])
        )
    if len(ckey) > 1 and ckey[1] is not None:
        filters.append(
            't.season = {}'.format(ckey[1])
        )
    if len(ckey) > 2 and ckey[2] is not None:
        filters.append(
            't.level = {}'.format(ckey[2])
        )
    if len(ckey) > 3 and ckey[3] is not None:
        filters.append(
            't.group = {}'.format(ckey[3])
        )

    return models.Competitions().get_results(query={
        'filters': filters
    }, formatted=True).id.tolist()


def get_competition(ckey=None):
    if not is_number(ckey):
        cids = get_competition_ids(ckey)
        if len(cids) > 0:
            ckey = cids[0]
        else:
            return

    return models.Competitions().get_row(query={
        'filters': [
            't.id = {}'.format(ckey)
        ]
    })


def get_competition_id(ckey=None):
    cids = get_competition_ids(ckey)

    return cids[0] if len(cids) > 0 else None


def get_competitions_teams(ckey=None):
    cids = get_competition_ids(ckey)
    if is_number(cids):
        cids = [cids]

    team_cols = models.Teams().columns[1:]

    df = models.CompetitionsTeams().get_results(query={
        'relations': [
            {
                'model': models.Teams(),
                'key': 'team_id',
                'name': 'team'
            }
        ],
        'columns': [
            'competition_id', 'team_id'
        ] + ['team__{}'.format(c) for c in team_cols],
        'filters': [
            't.competition_id IN ({})'.format(','.join(np.array(cids).astype(str)))
        ]
    }, formatted=True).rename(columns=lambda x: x.replace('team__', ''))

    dg = models.InstatGamesTeams().get_agg(query={
        'columns': {
            'game_id': 'count',
            'goals': 'sum'
        },
        'filters': [
            't.competition_id IN ({})'.format(','.join(np.array(cids).astype(str))),
            't.instat_index > 0'
        ],
        'groupby': 'team_id'
    }).fillna(0).astype(int).rename(columns={
        'game_id__count': 'games',
        'goals__sum': 'goals'
    })

    df = df.merge(dg, on='team_id', how='left')

    return df


def get_team_game(ckey: list, day: int, team: str) -> dict:
    """
    Find the game of one team in one round, with the names and codes of both teams.

    The lookups are those of `setup_task` in `VeoGamesActions`, and so are the error messages.

    Parameters
    ----------
    ckey : list
        Competition key, `[tournament, season, level, group]`.
    day : int
        Round of the game.
    team : str
        Code of the team, in any case.

    Returns
    -------
    dict
        `tournament`, `season`, `level`, `group`, `competition_id`, `day`, `game_id` (the `id` of
        `teams_games`), `date`, `loc`, `team_id`, `team`, `code`, `rival_id`, `rival`, `rival_code`,
        `score_team`, `score_rival` and `result`.

    Raises
    ------
    ValueError
        If the competition, the team, the game or the rival is not in the database.
    """
    competition = '-'.join(str(part) for part in ckey)
    code = team.upper()

    comp = get_competition(ckey)
    if not comp:
        raise ValueError('No existe la competición {}'.format(competition))

    cteams = get_competitions_teams(comp['id']).set_index('code')
    if code not in cteams.index:
        raise ValueError('{} no está entre los equipos de {}'.format(code, competition))

    game = models.TeamsGames().get_row(query={
        'filters': [
            'competition_id = {}'.format(comp['id']),
            'team_id = {}'.format(cteams.loc[code, 'team_id']),
            'day = {}'.format(day)
        ]
    })
    if not game:
        raise ValueError('No hay partido de {} en la jornada {} de {} en teams_games'.format(
            code, int(day), competition
        ))

    rival_id = reference.missing_value(game.get('team_rival_id'))
    rivals = cteams[cteams.team_id == rival_id] if rival_id is not None else cteams.iloc[0:0]
    if rivals.empty:
        raise ValueError('El rival ({}) de {} en la jornada {} no está entre los equipos de {}'.format(
            reference.show_value(rival_id), code, int(day), competition
        ))

    def score(value: object) -> int | None:
        """Turn a stored score into an integer, None if it is missing."""
        value = reference.missing_value(value)
        return None if value is None else int(value)

    tournament, season, level, group = ckey
    return {
        'tournament': tournament,
        'season': int(season),
        'level': int(level),
        'group': int(group),
        'competition_id': int(comp['id']),
        'day': int(day),
        'game_id': int(game['id']),
        'date': reference.missing_value(game.get('date')),
        'loc': reference.missing_value(game.get('loc')),
        'team_id': int(cteams.loc[code, 'team_id']),
        'team': cteams.loc[code, 'name'],
        'code': code,
        'rival_id': int(rival_id),
        'rival': rivals['name'].iloc[0],
        'rival_code': rivals.index[0],
        'score_team': score(game.get('score_team')),
        'score_rival': score(game.get('score_rival')),
        'result': reference.missing_value(game.get('result'))
    }


def get_games_chunks(game_ids):
    games = models.InstatGames().get_results(query={
        'relations': [
            {
                'model': models.Competitions(),
                'key': 'competition_id',
                'name': 'c'
            },
            {
                'model': models.Teams(),
                'key': 'team_home_id',
                'name': 't1'
            },
            {
                'model': models.Teams(),
                'key': 'team_away_id',
                'name': 't2'
            }
        ],
        'columns': [
            ['c', 'tournament'], ['c', 'season'], ['c', 'level'], ['c', 'group'],
            ['t', 'day'], ['t1', 'code'], ['t2', 'code']
        ],
        'filters': [
            'game_id IN ({})'.format(','.join(game_ids))
        ]
    }).astype(str)
    games['t__day'] = games['t__day'].str.zfill(2)

    chunks = games.apply(lambda x: '-'.join(list(x)).lower(), axis=1).tolist()

    return sorted(chunks)


def build_game_timeline(data, sel_team=None):
    actions = sorted(data.action.unique())
    teams = sorted(data.team.unique())
    if sel_team is not None:
        teams = list(np.roll(teams, teams.index(sel_team)))

    gtl = np.zeros((data.second.max() + 1, len(actions)))

    rows = data[['second', 'team', 'num', 'action']].values
    for row in rows:
        second, team, num, action = row
        gtl[second, actions.index(action)] = num if team == sel_team else -num

    gtl = pd.DataFrame(gtl, columns=actions)
    gtl = gtl.where(gtl != 0, np.nan)

    return gtl


def build_pitch(orientation='horizontal', **pitch_params):
    """
    Build the mplsoccer pitch on which the pitch plots are drawn.

    The library is imported here, when a pitch is actually built, so that the pipelines can use the lookups of
    this module without `mplsoccer` being installed.

    Parameters
    ----------
    orientation : str
        `'vertical'` for a pitch attacking upwards; any other value gives a horizontal one.
    pitch_params : dict
        Keyword arguments for the pitch constructor.

    Returns
    -------
    mplsoccer.Pitch or mplsoccer.VerticalPitch
        The pitch, not drawn yet.
    """
    from mplsoccer import Pitch, VerticalPitch

    if orientation == 'vertical':
        return VerticalPitch(**pitch_params)

    return Pitch(**pitch_params)


def video_extract_event(vpath, t1, t2=None, msec=None, key=None):
    """
    Cut the seconds of an event out of a game video and save them next to it.

    Parameters
    ----------
    vpath : str
        Path of the `.mp4` video.
    t1 : float
        Second at which the event starts; rounded down.
    t2 : float, optional
        Second at which the event ends; rounded up. Defaults to `t1`.
    msec : float, optional
        Margin, in seconds, added before `t1` and after `t2`.
    key : str, optional
        Suffix added to the name of the clip.

    Returns
    -------
    str or None
        Path of the clip (`<video>__<t1>_<t2>[_<key>].mp4`), or None when the range is empty.
    """
    from moviepy import VideoFileClip

    t1 = int(np.floor(t1))
    t2 = int(np.ceil(t2)) if t2 is not None else t1
    msec = int(msec) if msec is not None else 0

    t1 = t1 - msec
    t2 = t2 + msec

    if t1 == t2:
        return

    suffix = f'{t1}_{t2}'
    if key is not None:
        suffix = f'{suffix}_{key}'
    spath = vpath.replace('.mp4', f'__{suffix}.mp4')

    with VideoFileClip(vpath) as video:
        clip = video.subclipped(t1, t2)
        clip.write_videofile(spath)

    return spath


def video_extract_frame(vpath, t, key='s'):
    """
    Save the frame of a game video at a given instant as an image next to it.

    Parameters
    ----------
    vpath : str
        Path of the `.mp4` video.
    t : float
        Instant of the frame, in seconds.
    key : str, optional
        Suffix added to the name of the image.

    Returns
    -------
    str
        Path of the image (`<video>__<second>[_<key>].png`).
    """
    from moviepy import VideoFileClip

    t = float(t)

    suffix = str(int(np.floor(t)))
    if key is not None:
        suffix = f'{suffix}_{key}'
    spath = vpath.replace('.mp4', f'__{suffix}.png')

    with VideoFileClip(vpath) as video:
        frame = video.get_frame(t)
        Image.fromarray(np.array(frame)).save(spath)

    return spath


def print_games_goals(data, idx_map=None, header=None, sort=None, title=None, note=None, show=True, path=None):
    header = header or [
        'Equipo xGoles', 'Equipo Goles', 'Rival Goles', 'Rival xGoles',
        'xGoles Netos', 'Goles Netos', 'Goles Ganados'
    ]
    meta = {
        'Equipo xGoles': 'num',
        'Equipo Goles': 'int',
        'Rival Goles': 'int',
        'Rival xGoles': 'num',
        'xGoles Netos': 'num',
        'Goles Netos': 'int',
        'Goles Ganados': 'num'
    }
    names = dict(zip(
        list(meta),
        header
    ))

    bars = [
        {
            'color': ['red-light', 'green-light'],
            'subset': ['xGoles Netos', 'Goles Netos', 'Goles Ganados'],
            'align': 'zero'
        }
    ]

    df = pd.concat([
        data.loc[pd.IndexSlice[:, 0], :].droplevel('split')[['xGoles', 'Goles']].add_prefix('Equipo '),
        data.loc[pd.IndexSlice[:, 1], :].droplevel('split')[['xGoles', 'Goles']].add_prefix('Rival ')
    ], axis=1).rename_axis(None)

    df['xGoles Netos'] = df['Equipo xGoles'] - df['Rival xGoles']
    df['Goles Netos'] = df['Equipo Goles'] - df['Rival Goles']
    df['Goles Ganados'] = df['Goles Netos'] - df['xGoles Netos']

    if sort is not None:
        df = df[names].sort_values(sort)
    else:
        df = df[names].sort_index()

    for i, bar in enumerate(bars):
        bars[i]['vmax'] = df[bar['subset']].abs().max().max() * 1.1

    if idx_map is not None:
        df.index = df.index.map(idx_map)

    dfs = get_df_styler(
        df,
        meta=meta,
        names=names,
        header=header,
        bars=bars,
        styles=table_styles,
        title=title,
        note=note
    )

    print_styler(dfs=dfs, show=show, path=path)


def print_players_goals(data, header=None, sort=None, title=None, note=None, show=True, path=None):
    header = header or [
        'Tiros', 'Tiros a Puerta', 'Goles', 'xGoles',
        'xGoles por Tiro', 'Goles por Tiro', 'Goles Ganados'
    ]
    meta = {
        'Tiros': 'num',
        'Tiros a Puerta': 'num',
        'Goles': 'num',
        'xGoles': 'num',
        'xGoles por Tiro': 'num',
        'Goles por Tiro': 'num',
        'Goles Ganados': 'num'
    }
    names = dict(zip(
        list(meta),
        header
    ))

    bars = [
        {
            'color': 'blue-light',
            'subset': ['Goles', 'xGoles'],
            'vmin': 0
        },
        {
            'color': ['red-light', 'green-light'],
            'subset': ['Goles Ganados'],
            'align': 'zero'
        }
    ]

    df = pd.DataFrame(data)

    if sort is not None:
        df = df[names].sort_values(sort, ascending=False)
    else:
        df = df[names].sort_index(ascending=False)

    for i, bar in enumerate(bars):
        bars[i]['vmax'] = df[bar['subset']].abs().max().max() * 1.1

    dfs = get_df_styler(
        df,
        meta=meta,
        names=names,
        header=header,
        bars=bars,
        styles=table_styles,
        title=title,
        note=note
    )

    print_styler(dfs=dfs, show=show, path=path)


def plot_games_goals(data, idx_map=None, ax=None, show=True, path=None, **kwargs):
    _plt_params = dict(
        legend=True, title=None, note=None
    )
    _fig_params = dict(
        figsize=(20, 8)
    )

    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    df = pd.concat([
        data.loc[pd.IndexSlice[:, 0], :].droplevel('split')[['xGoles', 'Goles']].add_prefix('Equipo '),
        data.loc[pd.IndexSlice[:, 1], :].droplevel('split')[['xGoles', 'Goles']].add_prefix('Rival ')
    ], axis=1)
    df_max = df.max().max() * 1.05
    df_split = {
        'green': df[df['Equipo Goles'] > df['Rival Goles']].reindex(df.index),
        'grey': df[df['Equipo Goles'] == df['Rival Goles']].reindex(df.index),
        'red': df[df['Equipo Goles'] < df['Rival Goles']].reindex(df.index)
    }

    fig, ax = create_figure(ax=ax, **fig_params)

    for c, d in df_split.items():
        plot_series(
            d[['Equipo Goles', 'Rival Goles']],
            kind='top',
            disp='split',
            ymin=0,
            ymax=df_max,
            yticks=1,
            cm=c,
            alpha=[0.8, 0.4],
            marker='.',
            legend=False,
            ax=ax
        )

        plot_series(
            d[['Equipo xGoles', 'Rival xGoles']],
            kind='bar',
            disp='split',
            ymin=0,
            ymax=df_max,
            yticks=1,
            cm=c,
            alpha=[0.8, 0.4],
            legend=False,
            ax=ax
        )

    if idx_map is not None:
        ax.set_xticklabels([idx_map[i] for i in ax.get_xticks()])
        set_cat_locator(ax=ax)

    if plt_params['legend']:
        lh = {
            label: handle for handle, label in zip(*ax.get_legend_handles_labels())
        }
        ax.legend(
            handles=lh.values(),
            labels=lh.keys(),
            loc='upper left',
            ncol=2
        )

    set_title(plt_params['title'], ax=ax)
    set_note(plt_params['note'], ax=ax)

    plot_figure(show=show, path=path, fig=fig)


def plot_metrics_grid(data, grid, err=None, cmap=None, ax=None, show=True, path=None, **kwargs):
    _plt_params = dict(
        disp=None, annot=False, annot_zero=True, legend=True, leg_cols=None, title=None, note=None
    )
    _fig_params = dict(
        n_cols=2, share=False, figsize=(20, 8)
    )

    df = to_pandas(data)

    df_lim = df.copy()
    if err is not None:
        for c in df.columns:
            if c in err.columns:
                df_lim[c] = df[c] + err[c]

    if df.index.nlevels > 1:
        splits = df.index.get_level_values(1).unique().tolist()
        d_split = [df.loc[pd.IndexSlice[:, s], :].droplevel('split') for s in splits]
        d_lim = [df_lim.loc[pd.IndexSlice[:, s], :].droplevel('split') for s in splits]
    else:
        splits = None
        d_split = [df.copy()]
        d_lim = [df_lim.copy()]

    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    n_items = len(grid) * len(d_split)

    fig, axs = create_figure(n=n_items, **fig_params)
    i = 0

    if not isinstance(grid, dict):
        grid = {i[0]: i for i in grid}

    if cmap is None:
        cmap = pd.Series('blue', index=d_split[0].index)

    for name, keys in grid.items():
        if plt_params['disp'] == 'stacked' or len(keys) > 3:
            ymax = np.max([d[keys].sum(axis=1).max() for d in d_lim]) * 1.3
        else:
            ymax = np.max([d[keys[0]].max() for d in d_lim]) * 1.15

        for j, ds in enumerate(d_split):
            title = '{} [{}]'.format(name, splits[j]) if splits is not None else name
            idx_map = dict(zip(np.arange(ds.shape[0]), ds.index))

            for c in cmap.unique():
                d_ = ds[cmap == c].reindex(ds.index).rename({v: k for k, v in idx_map.items()})[keys]

                if plt_params['disp'] == 'stacked' or len(keys) > 3:
                    plot_series(
                        d_,
                        kind='bar',
                        disp='stacked',
                        annot=plt_params['annot'],
                        annot_zero=plt_params['annot_zero'],
                        ymin=0,
                        ymax=ymax,
                        cm=c,
                        alpha=[1 - 1 / len(keys) * i for i in np.arange(len(keys))],
                        legend=plt_params['legend'],
                        leg_cols=plt_params['leg_cols'],
                        title=title,
                        ax=axs[i]
                    )
                else:
                    col_params = {
                        keys[0]: dict(
                            yaxis='left',
                            kind='bar',
                            annot=plt_params['annot'],
                            annot_zero=plt_params['annot_zero'],
                            ymin=0,
                            ymax=ymax,
                            cm=c
                        )
                    }
                    if len(keys) > 1:
                        col_params[keys[0]]['alpha'] = 0.5
                        col_params[keys[1]] = dict(
                            yaxis='left',
                            kind='bar',
                            annot=plt_params['annot'],
                            annot_zero=plt_params['annot_zero'],
                            cm=c
                        )
                    if len(keys) > 2:
                        col_params[keys[0]]['yticks'] = 'n10'
                        col_params[keys[2]] = dict(
                            yaxis='right',
                            kind='top',
                            marker='.',
                            ylim=[0, 100],
                            yticks='n10',
                            yfmt='{}%',
                            cm='yellow'
                        )

                    plot_series(
                        d_,
                        col_params=col_params,
                        legend=plt_params['legend'],
                        leg_cols=plt_params['leg_cols'],
                        title=title,
                        ax=axs[i]
                    )

                    if err is not None and keys[0] in err.columns:
                        idx = d_.index.values
                        x = d_[keys[0]].values
                        yerr = err[keys[0]].values

                        idx = idx[~np.isnan(x)]
                        x = x[~np.isnan(x)]
                        yerr = yerr[~np.isnan(x)]

                        axs[i].errorbar(
                            idx, x, yerr=yerr,
                            color=colors['yellow'], elinewidth=3, lw=0
                        )

            i += 1

    for a in axs:
        a.set_xticklabels([idx_map[i] for i in a.get_xticks()])
        set_cat_locator(ax=a)

    set_title(plt_params['title'])
    set_note(plt_params['note'], size='large')

    adjust_figure(fig=fig, n=n_items, **fig_params)
    plot_figure(show=show, path=path, fig=fig)


def plot_pitch_scatter(x, y, ax=None, show=True, path=None, **kwargs):
    """
    Draw points on a 105x68 football pitch.

    Parameters
    ----------
    x, y : array-like
        Pitch coordinates of the points.
    ax : matplotlib.axes.Axes, optional
        Axes to draw on; a new figure is created when omitted.
    show : bool
        Whether to show the figure.
    path : str, optional
        File where the figure is saved.
    **kwargs
        Options, given by name or inside the `pitch_params`, `plt_params` and `fig_params` dicts; a name given
        directly is ignored unless it is one of the defaults at the top of the function. The main ones are
        `orientation` (`'horizontal'` or `'vertical'`), `s`, `cm`, `ecm` and `alpha` for the markers, `arrows` (True
        to link consecutive points, or a list of `[x1, y1, x2, y2]`), `angles` (points whose angle to the goal is
        shaded), `annot` (True to label with the index of `x`, or a list of labels) with `annot_loc`, `vlines` and
        `hlines` for dashed guides, `title` and `note`.

    Returns
    -------
    mplsoccer.Pitch, mplsoccer.VerticalPitch or None
        The pitch built by `build_pitch` when drawing on a given `ax`; None when the function created its own
        figure, which is closed once shown or saved.
    """
    _pitch_params = dict(
        line_zorder=2, pitch_type='custom', pitch_length=105, pitch_width=68
    )
    _plt_params = dict(
        orientation='horizontal', s=50, arrows=False, angles=None, vlines=None, hlines=None,
        annot=False, annot_loc=None, cm=None, ecm=None, alpha=None, title=None, note=None
    )
    _fig_params = dict(
        figsize=(16, 9)
    )

    sx = to_pandas(x, pdtype='Series')
    sy = to_pandas(y, pdtype='Series')

    pitch_params = get_params(_pitch_params, None, 'pitch_params', **kwargs)
    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    pitch_params['line_color'] = pitch_params.get('line_color', get_color('grey-light'))

    if plt_params['cm'] is None:
        cm = colors[palette[0]]
    elif is_array(plt_params['cm']):
        cm = [get_color(c) for c in plt_params['cm']]
    else:
        cm = colors[plt_params['cm']] if plt_params['cm'] in colors else plt_params['cm']

    if plt_params['ecm'] is None:
        ecm = cm
    elif is_array(plt_params['ecm']):
        ecm = [get_color(c) for c in plt_params['ecm']]
    else:
        ecm = colors[plt_params['ecm']] if plt_params['ecm'] in colors else plt_params['ecm']

    fig, ax = create_figure(ax=ax, **fig_params)

    pitch = build_pitch(plt_params['orientation'], **pitch_params)

    pitch.draw(ax=ax)

    pitch.scatter(sx, sy, s=plt_params['s'], color=cm, edgecolors=ecm, alpha=plt_params['alpha'], zorder=3, ax=ax)

    if not is_empty(plt_params['arrows']):
        if is_array(plt_params['arrows']):
            arrows = plt_params['arrows']
        else:
            arrows = [[sx[i], sy[i], sx[i + 1], sy[i + 1]] for i in np.arange(len(sx) - 1)]

        for arrow in arrows:
            pitch.arrows(
                arrow[0], arrow[1], arrow[2], arrow[3],
                color=get_color('grey-light'), width=2, headwidth=4, headlength=6,
                ax=ax
            )

    if plt_params['angles'] is not None:
        for angle in plt_params['angles']:
            pitch.goal_angle(angle[0], angle[1], color=get_color('blue'), alpha=0.2, ax=ax)

    if not is_empty(plt_params['annot']):
        if is_array(plt_params['annot']):
            annot = plt_params['annot']
        else:
            annot = sx.index

        if plt_params['orientation'] == 'vertical':
            if plt_params['annot_loc'] == 'inside':
                for i in np.arange(len(sy)):
                    ax.text(sy.iloc[i], sx.iloc[i], annot[i], va='center', ha='center', size='small', color='w', weight='semibold')
            else:
                offset = np.abs(np.subtract(*ax.get_xlim()) / 60)
                for i in np.arange(len(sy)):
                    ax.annotate(annot[i], (sy.iloc[i], sx.iloc[i] + offset))
        else:
            if plt_params['annot_loc'] == 'inside':
                for i in np.arange(len(sx)):
                    ax.text(sx.iloc[i], sy.iloc[i], annot[i], va='center', ha='center', size='small', color='w', weight='semibold')
            else:
                offset = np.abs(np.subtract(*ax.get_ylim()) / 60)
                for i in np.arange(len(sx)):
                    ax.annotate(annot[i], (sx.iloc[i], sy.iloc[i] + offset))

    if plt_params['vlines'] is not None:
        for p in plt_params['vlines']:
            ax.axvline(p, color=get_color('grey-light'), ls='--', lw=2, alpha=0.5)

    if plt_params['hlines'] is not None:
        for p in plt_params['hlines']:
            ax.axhline(p, color=get_color('grey-light'), ls='--', lw=2, alpha=0.5)

    font_kwargs = {}
    if pitch_params.get('pitch_color') == 'grass':
        font_kwargs['color'] = 'white'
    title_y = 0.96 if fig is not None else 0.98

    set_title(plt_params['title'], y=title_y, ax=ax, **font_kwargs)
    set_note(plt_params['note'], x=35, y=20, ax=ax, **font_kwargs)

    plot_figure(show=show, path=path, fig=fig)

    if fig is None or len(fig.axes) > 0:
        return pitch


def plot_pitch_scatter_grid(data, show=True, path=None, **kwargs):
    _pitch_params = dict(
        line_zorder=2, pitch_type='custom', pitch_length=105, pitch_width=68
    )
    _plt_params = dict(
        orientation='horizontal', s=50, arrows=False, angles=None, vlines=None, hlines=None,
        annot=False, annot_loc=None, cm=None, ecm=None, alpha=None, title=None, note=None
    )
    _fig_params = dict(
        n_cols=2, figsize=(16, 9)
    )

    items = list(data.keys())
    n_items = len(items)

    pitch_params = get_params(_pitch_params, None, 'pitch_params', **kwargs)
    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    fig, axs = create_figure(n=n_items, **fig_params)

    for i, item in enumerate(items):
        item_plt_params = dict(plt_params) | dict(title=item, note=None)
        item_fig_params = dict(fig_params) | dict(figsize=None)

        for key in ['s', 'cm', 'ecm', 'annot', 'arrows', 'angles']:
            if isinstance(item_plt_params[key], dict):
                item_plt_params[key] = item_plt_params[key][item]

        xy = data[item]
        cx = xy.cx.values
        cy = xy.cy.values

        plot_pitch_scatter(
            cx, cy,
            ax=axs[i],
            pitch_params=pitch_params,
            plt_params=item_plt_params,
            fig_params=item_fig_params
        )

    set_title(plt_params['title'])
    set_note(plt_params['note'], size='large')

    adjust_figure(fig=fig, n=n_items, h_pad=0.8, **fig_params)
    plot_figure(show=show, path=path, fig=fig)


def plot_pitch_heatmap(x, y, ax=None, show=True, path=None, **kwargs):
    """
    Draw a heatmap of points on a 105x68 football pitch.

    Parameters
    ----------
    x, y : array-like
        Pitch coordinates of the points.
    ax : matplotlib.axes.Axes, optional
        Axes to draw on; a new figure is created when omitted.
    show : bool
        Whether to show the figure.
    path : str, optional
        File where the figure is saved.
    **kwargs
        Options, given by name or inside the `pitch_params`, `plt_params` and `fig_params` dicts; a name given
        directly is ignored unless it is one of the defaults at the top of the function. There is also a
        `kde_params` dict. The main options are `orientation` (`'horizontal'` or `'vertical'`), `bins`
        (`'positional'`, `'kde'` or the bins of a regular grid), `stat` (`'count'` or `'probability'`), `cm`,
        `show_points`, `annot` with `annot_zero` and `fontsize`, `title` and `note`.

    Returns
    -------
    mplsoccer.Pitch, mplsoccer.VerticalPitch or None
        The pitch built by `build_pitch` when drawing on a given `ax`; None when the function created its own
        figure, which is closed once shown or saved.
    """
    _pitch_params = dict(
        line_zorder=2, pitch_type='custom', pitch_length=105, pitch_width=68
    )
    _kde_params = dict(
        fill=True, levels=100, thresh=0, cut=10
    )
    _plt_params = dict(
        orientation='horizontal', stat='count', bins='positional', show_points=False, fontsize=20,
        cm=None, annot=False, annot_zero=True, title=None, note=None
    )
    _fig_params = dict(
        figsize=(16, 9)
    )

    sx = to_pandas(x, pdtype='Series')
    sy = to_pandas(y, pdtype='Series')

    pitch_params = get_params(_pitch_params, None, 'pitch_params', **kwargs)
    kde_params = get_params(_kde_params, None, 'kde_params', **kwargs)
    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    normalize = True if plt_params['stat'] == 'probability' else False
    pitch_params['line_color'] = pitch_params.get('line_color', get_color('grey-light'))

    cmap = plt_params['cm'] or 'blue'
    if not isinstance(cmap, mcolors.Colormap):
        if is_array(cmap):
            cmap = build_color_cat_map(cmap)
        elif '#' in cmap or cmap in colors:
            cmap = build_color_seq_map(get_color(cmap))

    fig, ax = create_figure(ax=ax, **fig_params)

    pitch = build_pitch(plt_params['orientation'], **pitch_params)

    pitch.draw(ax=ax)

    if plt_params['bins'] == 'kde':
        bs = None
        mesh = pitch.kdeplot(sx, sy, cmap=cmap, ax=ax, **kde_params)
    elif plt_params['bins'] == 'positional':
        bs = pitch.bin_statistic_positional(sx, sy, positional='full', statistic='count', normalize=normalize)
        mesh = pitch.heatmap_positional(bs, edgecolors='white', cmap=cmap, zorder=1, ax=ax)
    else:
        bs = pitch.bin_statistic(sx, sy, bins=plt_params['bins'], statistic='count', normalize=normalize)
        mesh = pitch.heatmap(bs, edgecolors='white', cmap=cmap, zorder=1, ax=ax)

    if plt_params['show_points']:
        pitch.scatter(sx, sy, s=30, c=get_color('grey-light'), lw=0, alpha=0.5, edgecolor='k', zorder=3, ax=ax)

    if plt_params['annot'] and bs is not None:
        try:
            ax.draw(ax.figure.canvas.get_renderer())
        except AttributeError:
            pass

        if not isinstance(mesh, list):
            mesh = [mesh]
        if not isinstance(bs, list):
            bs = [bs]

        for i in np.arange(len(bs)):
            statistic = np.ravel(bs[i]['statistic'])

            if plt_params['stat'] == 'probability':
                annot = np.array(['{}%'.format(format_number(np.round(100 * i))) if plt_params['annot_zero'] or i > 0 else '' for i in statistic])
            else:
                annot = np.array([format_number(np.round(i)) if plt_params['annot_zero'] or i > 0 else '' for i in statistic])

            if plt_params['orientation'] == 'vertical':
                cx = np.ravel(bs[i]['cy'])
                cy = np.ravel(bs[i]['cx'])
            else:
                cx = np.ravel(bs[i]['cx'])
                cy = np.ravel(bs[i]['cy'])

            cs = np.array([get_text_color(color) for color in mesh[i].get_fc()])

            for j in np.arange(len(annot)):
                ax.text(
                    cx[j],
                    cy[j],
                    c=cs[j],
                    s=annot[j],
                    ha='center',
                    va='center',
                    fontsize=plt_params['fontsize']
                )

    font_kwargs = {}
    if pitch_params.get('pitch_color') == 'grass':
        font_kwargs['color'] = 'white'
    title_y = 0.96 if fig is not None else 0.98

    set_title(plt_params['title'], y=title_y, ax=ax, **font_kwargs)
    set_note(plt_params['note'], x=35, y=20, ax=ax, **font_kwargs)

    plot_figure(show=show, path=path, fig=fig)

    if fig is None or len(fig.axes) > 0:
        return pitch


def plot_pitch_heatmap_grid(data, show=True, path=None, **kwargs):
    _pitch_params = dict(
        line_zorder=2, pitch_type='custom', pitch_length=105, pitch_width=68
    )
    _kde_params = dict(
        fill=True, levels=100, thresh=0, cut=10
    )
    _plt_params = dict(
        orientation='horizontal', stat='count', bins='positional', show_points=False, fontsize=20,
        cm=None, annot=False, annot_zero=True, title=None, note=None
    )
    _fig_params = dict(
        n_cols=2, figsize=(16, 9)
    )

    items = list(data.keys())
    n_items = len(items)

    pitch_params = get_params(_pitch_params, None, 'pitch_params', **kwargs)
    kde_params = get_params(_kde_params, None, 'kde_params', **kwargs)
    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    fig, axs = create_figure(n=n_items, **fig_params)

    for i, item in enumerate(items):
        item_plt_params = dict(plt_params) | dict(title=item, note=None)
        item_fig_params = dict(fig_params) | dict(figsize=None)

        xy = data[item]
        cx = xy.cx.values
        cy = xy.cy.values

        plot_pitch_heatmap(
            cx, cy,
            ax=axs[i],
            pitch_params=pitch_params,
            kde_params=kde_params,
            plt_params=item_plt_params,
            fig_params=item_fig_params
        )

    set_title(plt_params['title'])
    set_note(plt_params['note'], size='large')

    adjust_figure(fig=fig, n=n_items, h_pad=0.8, **fig_params)
    plot_figure(show=show, path=path, fig=fig)


def plot_pitch_clip(data, sel_team, ax=None, show=True, path=None, **kwargs):
    """
    Draw the events of a play on a 105x68 football pitch: a marker per event with the number of the player,
    arrows for shots, passes, interceptions and bad controls, dashed lines for the other moves, and the angle to
    the goal of each shot.

    Parameters
    ----------
    data : pandas.DataFrame
        Events of the play, one per row, with the columns `team`, `num`, `position`, `event_type`, `event`,
        `success`, `cx`, `cy`, `dx`, `dy` and `dst`. Rows with `dst` equal to 0 are skipped.
    sel_team : str
        Team drawn in blue, attacking the right goal; the other one is drawn in yellow.
    ax : matplotlib.axes.Axes, optional
        Axes to draw on; a new figure is created when omitted.
    show : bool
        Whether to show the figure.
    path : str, optional
        File where the figure is saved.
    **kwargs
        Options, given by name or inside the `pitch_params`, `plt_params` and `fig_params` dicts; a name given
        directly is ignored unless it is one of the defaults at the top of the function. The main ones are
        `orientation` (`'horizontal'` or `'vertical'`), `reverse` (swap the colours and goals of the teams), `s`,
        `cm` and `ecm` (one value per event), `title` and `note`.

    Returns
    -------
    mplsoccer.Pitch, mplsoccer.VerticalPitch or None
        The pitch built by `build_pitch` when drawing on a given `ax`; None when the function created its own
        figure, which is closed once shown or saved.
    """
    _pitch_params = dict(
        line_zorder=2, pitch_type='custom', pitch_length=105, pitch_width=68
    )
    _plt_params = dict(
        orientation='horizontal', reverse=False, s=None, cm=None, ecm=None, alpha=None,
        title=None, note=None
    )
    _fig_params = dict(
        figsize=(16, 9)
    )

    df = to_pandas(data, pdtype='DataFrame').reset_index()

    pitch_params = get_params(_pitch_params, None, 'pitch_params', **kwargs)
    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    pitch_params['line_color'] = pitch_params.get('line_color', get_color('grey-light'))

    scatter = []
    arrows = []
    lines = []
    angles = []
    player = None

    for i, row in df.iterrows():
        if row.dst == 0:
            continue

        alpha = plt_params['alpha']

        if player is None or player != row[['team', 'num']].tolist():
            if plt_params['s'] is not None and i < len(plt_params['s']) and plt_params['s'][i] is not None:
                s = plt_params['s'][i]
            else:
                s = 300
            annot = row.num if row.position != 'gk' else 'P'
        else:
            if plt_params['s'] is not None and i < len(plt_params['s']) and plt_params['s'][i] is not None:
                s = plt_params['s'][i]
            else:
                s = 50
            annot = ''

        if plt_params['cm'] is not None and i < len(plt_params['cm']) and plt_params['cm'][i] is not None:
            cm = plt_params['cm'][i]
        elif plt_params['reverse']:
            cm = get_color('blue') if row.team != sel_team else get_color('yellow')
        else:
            cm = get_color('blue') if row.team == sel_team else get_color('yellow')

        if plt_params['ecm'] is not None and i < len(plt_params['ecm']) and plt_params['ecm'][i] is not None:
            ecm = plt_params['ecm'][i]
        else:
            ecm = cm

        scatter.append([
            row.cx, row.cy, s, cm, ecm, alpha, annot
        ])

        player = row[['team', 'num']].tolist()

        if row.event_type in ['shot', 'pass', 'interception', 'bad_control']:
            cm = get_color('green-light') if row.success == 1 else get_color('red-light')
            arrows.append([
                row.cx, row.cy, row.dx, row.dy, cm
            ])
        elif row.event in ['take_on', 'dribble']:
            cm = get_color('green-light') if row.success == 1 else get_color('red-light')
            lines.append([
                row.cx, row.cy, row.dx, row.dy, cm
            ])
        else:
            cm = get_color('grey-light')
            lines.append([
                row.cx, row.cy, row.dx, row.dy, cm
            ])

        if row.event_type == 'shot':
            cm = get_color('green-light') if row.success == 1 else get_color('red-light')
            if plt_params['reverse']:
                goal = 'right' if row.team != sel_team else 'left'
            else:
                goal = 'right' if row.team == sel_team else 'left'
            angles.append([
                row.cx, row.cy, cm, goal
            ])

    scatter = pd.DataFrame(scatter, columns=['cx', 'cy', 's', 'cm', 'ecm', 'alpha', 'annot'])
    arrows = pd.DataFrame(arrows, columns=['cx', 'cy', 'dx', 'dy', 'cm'])
    lines = pd.DataFrame(lines, columns=['cx', 'cy', 'dx', 'dy', 'cm'])
    angles = pd.DataFrame(angles, columns=['cx', 'cy', 'cm', 'goal'])

    fig, ax = create_figure(ax=ax, **fig_params)

    pitch = build_pitch(plt_params['orientation'], **pitch_params)

    pitch.draw(ax=ax)

    pitch.scatter(
        scatter.cx, scatter.cy, color=scatter.cm, edgecolors=scatter.ecm, s=scatter.s,
        zorder=3, ax=ax
    )

    if arrows.shape[0] > 0:
        pitch.arrows(
            arrows.cx, arrows.cy, arrows.dx, arrows.dy, color=arrows.cm,
            width=2, headwidth=4, headlength=8, ax=ax
        )

    if lines.shape[0] > 0:
        pitch.lines(
            lines.cx, lines.cy, lines.dx, lines.dy, color=lines.cm,
            lw=2, ls='--', ax=ax
        )

    if angles.shape[0] > 0:
        for i, angle in angles.iterrows():
            pitch.goal_angle(
                angle.cx, angle.cy, color=angle.cm, goal=angle.goal,
                alpha=0.2, ax=ax
            )

    if plt_params['orientation'] == 'vertical':
        for i in np.arange(len(scatter.cy)):
            ax.text(
                scatter.cy.iloc[i], scatter.cx.iloc[i], scatter.annot[i],
                va='center', ha='center', size='small', color='w', weight='semibold'
            )
    else:
        for i in np.arange(len(scatter.cx)):
            ax.text(
                scatter.cx.iloc[i], scatter.cy.iloc[i], scatter.annot[i],
                va='center', ha='center', size='small', color='w', weight='semibold'
            )

    font_kwargs = {}
    if pitch_params.get('pitch_color') == 'grass':
        font_kwargs['color'] = 'white'
    title_y = 0.96 if fig is not None else 0.98

    set_title(plt_params['title'], y=title_y, ax=ax, **font_kwargs)
    set_note(plt_params['note'], x=35, y=20, ax=ax, **font_kwargs)

    plot_figure(show=show, path=path, fig=fig)

    if fig is None or len(fig.axes) > 0:
        return pitch


def plot_pitch_clip_grid(data, sel_team, show=True, path=None, **kwargs):
    _pitch_params = dict(
        line_zorder=2, pitch_type='custom', pitch_length=105, pitch_width=68
    )
    _plt_params = dict(
        orientation='horizontal', reverse=False, s=None, cm=None, ecm=None, alpha=None,
        title=None, note=None
    )
    _fig_params = dict(
        n_cols=2, figsize=(16, 9)
    )

    items = list(data.keys())
    n_items = len(items)

    pitch_params = get_params(_pitch_params, None, 'pitch_params', **kwargs)
    plt_params = get_params(_plt_params, None, 'plt_params', **kwargs)
    fig_params = get_params(_fig_params, None, 'fig_params', **kwargs)

    fig, axs = create_figure(n=n_items, **fig_params)

    for i, item in enumerate(items):
        item_plt_params = dict(plt_params) | dict(title=item, note=None)
        item_fig_params = dict(fig_params) | dict(figsize=None)

        for key in ['s', 'cm', 'ecm', 'alpha']:
            if isinstance(item_plt_params[key], dict):
                item_plt_params[key] = item_plt_params[key][item]

        plot_pitch_clip(
            data[item], sel_team,
            ax=axs[i],
            pitch_params=pitch_params,
            plt_params=item_plt_params,
            fig_params=item_fig_params
        )

    set_title(plt_params['title'])
    set_note(plt_params['note'], size='large')

    adjust_figure(fig=fig, n=n_items, h_pad=0.8, **fig_params)
    plot_figure(show=show, path=path, fig=fig)
