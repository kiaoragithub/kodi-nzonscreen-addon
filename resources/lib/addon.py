import os
import sys
import urllib.parse
from datetime import datetime

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from . import nzos

HANDLE = int(sys.argv[1])
BASE_URL = sys.argv[0]
ADDON = xbmcaddon.Addon()
SESSION_FILE = os.path.join(xbmcvfs.translatePath(ADDON.getAddonInfo('profile')), 'session.cookies')

ROOT = [
    ('Featured & latest', 'page', {'path': '/'}),
    ('Television in NZ', 'page', {'path': '/television-in-nz/'}),
    ('Film in NZ', 'page', {'path': '/film-in-nz/'}),
    ('Series', 'results', {'category': 'Series', 'sort': '-last_published_at'}),
    ('Music videos', 'results', {'category': 'Music video', 'sort': '-last_published_at'}),
    ('Music artists', 'results', {'category': 'Music artist', 'sort': 'title'}),
    ('Collections', 'results', {'category': 'Collection', 'sort': '-last_published_at'}),
    ('Collection themes', 'collectionfilters', {}),
    ('Interviews', 'results', {'category': 'Interview', 'sort': '-last_published_at'}),
    ('Interview collections', 'results', {'category': 'Interview Group', 'sort': 'title'}),
    ('Profiles', 'results', {'category': 'Profile', 'sort': 'title'}),
    ('Profiles by role', 'profilefilters', {}),
    ('Commercials', 'results', {'category': 'Commercial', 'sort': '-last_published_at'}),
    ('Short films', 'results', {'category': 'Short film', 'sort': '-last_published_at'}),
    ('Web productions', 'results', {'category': 'Web', 'sort': '-last_published_at'}),
    ('NZOS+', 'page', {'path': '/nzos/'}),
]


def plugin_url(action, **kwargs):
    kwargs['action'] = action
    return BASE_URL + '?' + urllib.parse.urlencode(kwargs)


def item(label, url, folder=True, playable=False, art=None, info=None, context=None):
    li = xbmcgui.ListItem(label=label)
    if art:
        li.setArt({'thumb': art, 'poster': art, 'icon': art})
    if info:
        tag = li.getVideoInfoTag()
        if info.get('plot'): tag.setPlot(info['plot'])
        if info.get('title'): tag.setTitle(info['title'])
        if info.get('duration'): tag.setDuration(info['duration'])
    if playable:
        li.setProperty('IsPlayable', 'true')
    if context:
        li.addContextMenuItems(context)
    xbmcplugin.addDirectoryItem(HANDLE, url, li, isFolder=folder)


def root():
    item('Search', plugin_url('search'), True)
    item('Filtered search', plugin_url('filteredsearch'), True)
    item('My NZ On Screen account', plugin_url('account'), True)
    item('Browse by category, genre or decade', plugin_url('filters'), True)
    for label, action, params in ROOT:
        item(label, plugin_url(action, **params), True)
    xbmcplugin.setContent(HANDLE, 'videos')
    xbmcplugin.endOfDirectory(HANDLE)


def account_menu():
    try:
        user = nzos.current_user()
    except nzos.NZOSError as exc:
        if exc.status != 401:
            raise
        item('Sign in', plugin_url('login'), False)
        item('Create account on nzonscreen.com',
             plugin_url('website', url='https://www.nzonscreen.com/signup/'), False)
        xbmcplugin.endOfDirectory(HANDLE)
        return
    name = user.get('display_name') or user.get('name') or user.get('email') or 'Signed in'
    item('Signed in as ' + str(name), '', False)
    item('My watchlist', plugin_url('watchlist'), True)
    item('NZOS+ rentals and catalogue', plugin_url('page', path='/nzos/'), True)
    item('Account settings on nzonscreen.com',
         plugin_url('website', url='https://www.nzonscreen.com/settings/'), False)
    item('Sign out', plugin_url('logout'), False)
    xbmcplugin.endOfDirectory(HANDLE)


def login_dialog():
    save_password = ADDON.getSetting('save_password') == 'true'
    saved_email = ADDON.getSetting('account_email') if save_password else ''
    saved_password = ADDON.getSetting('account_password') if save_password else ''
    email = xbmcgui.Dialog().input('NZ On Screen email', defaultt=saved_email,
                                   type=xbmcgui.INPUT_ALPHANUM)
    if not email:
        return
    hide = getattr(xbmcgui, 'ALPHANUM_HIDE_INPUT', 0)
    password = xbmcgui.Dialog().input('NZ On Screen password', defaultt=saved_password,
                                      type=xbmcgui.INPUT_ALPHANUM, option=hide)
    if not password:
        return
    nzos.login(email.strip(), password)
    keep = xbmcgui.Dialog().yesno(
        'Save NZ On Screen password?',
        'Saving makes future sign-ins easier, but stores the password locally on this Kodi device.')
    ADDON.setSetting('save_password', 'true' if keep else 'false')
    ADDON.setSetting('account_email', email.strip() if keep else '')
    ADDON.setSetting('account_password', password if keep else '')
    xbmcgui.Dialog().notification('NZ On Screen', 'Signed in', xbmcgui.NOTIFICATION_INFO, 4000)
    xbmc.executebuiltin('Container.Refresh')


def logout_account():
    nzos.logout()
    ADDON.setSetting('save_password', 'false')
    ADDON.setSetting('account_email', '')
    ADDON.setSetting('account_password', '')
    xbmcgui.Dialog().notification('NZ On Screen', 'Signed out', xbmcgui.NOTIFICATION_INFO, 4000)
    xbmc.executebuiltin('Container.Refresh')


def _account_result(entry):
    if not isinstance(entry, dict):
        return None
    nested = entry.get('item') or entry.get('content') or entry.get('page') or entry
    if not isinstance(nested, dict):
        nested = entry
    result = dict(nested)
    result.setdefault('title', entry.get('title') or entry.get('displayName') or entry.get('name'))
    result.setdefault('html_url', entry.get('html_url') or entry.get('url') or entry.get('path'))
    result.setdefault('image', entry.get('image') or entry.get('thumbnail'))
    return result


def show_watchlist():
    data = nzos.my_list()
    entries = data.get('items') if isinstance(data, dict) else data
    for entry in entries or []:
        result = _account_result(entry)
        if result:
            result['_watchlist_id'] = entry.get('itemId') or result.get('itemId')
            search_result_to_item(result)
    xbmcplugin.setContent(HANDLE, 'videos')
    xbmcplugin.endOfDirectory(HANDLE)


def change_my_list(item_id, item_type='', remove=False):
    if remove:
        nzos.remove_from_my_list(item_id)
        message = 'Removed from watchlist'
    else:
        nzos.add_to_my_list(item_id, item_type)
        message = 'Added to watchlist'
    xbmcgui.Dialog().notification('NZ On Screen', message, xbmcgui.NOTIFICATION_INFO, 3500)
    xbmc.executebuiltin('Container.Refresh')


def website_notice(url):
    xbmcgui.Dialog().ok('Continue on NZ On Screen',
                        'For security, complete this account or payment action in a browser:\n' + url)


def classify(path, page_type=''):
    if page_type in ('VideoPage', 'MusicPage', 'InterviewPage'):
        return 'playpage'
    if page_type:
        return 'page'
    bits = [x for x in urllib.parse.urlsplit(path).path.split('/') if x]
    if not bits: return 'page'
    if bits[0] == 'videos' and len(bits) >= 2: return 'playpage'
    if bits[0] == 'all-music-videos' and len(bits) >= 2: return 'playpage'
    if bits[0] == 'all-series' and len(bits) >= 3:
        if len(bits) == 3 and bits[-1].startswith('season-'):
            return 'page'
        return 'playpage'
    return 'page'


def link_route(path, page_type=''):
    path = nzos.clean_url(path)
    if not path:
        return None
    parsed = urllib.parse.urlsplit(path)
    if parsed.path.rstrip('/') == '/search':
        params = urllib.parse.parse_qs(parsed.query)
        if not params:
            return 'search', {}
        def values(name):
            return ','.join(params.get(name, []))
        return 'results', {'query': values('s') or values('q'), 'genre': values('genres'),
                           'decade': values('decades'), 'category': values('media_category'),
                           'sort': values('sort')}
    if parsed.path.rstrip('/') == '/profile':
        return 'results', {'category': 'Profile', 'sort': 'title'}
    if parsed.path.rstrip('/') == '/collection':
        return 'results', {'category': 'Collection', 'sort': '-last_published_at'}
    return classify(path, page_type), {'path': path}


def video_label(video):
    return video['label'] + (' [Rental entitlement required]' if video.get('is_rental') else '')


def show_page(path):
    data = nzos.page_links(path)
    if data.get('page_type') == 'InterviewLandingPage' and data.get('page_id'):
        show_special('interview', str(data['page_id']))
        return
    if data.get('page_type') == 'ProfileListingPage':
        show_search(category='Profile', sort='title')
        return
    if nzos.programme_playlist(data['videos']):
        item('Play all parts', plugin_url('playall', path=path), False)
    for video in data['videos']:
        label = video_label(video) if len(data['videos']) > 1 else ('Play ' + video_label(video))
        item(label, plugin_url('play', video_id=video['video_id'], clip_label=video['label'],
                              page_title=data['title']), False, True)
    for link in data['links']:
        route = link_route(link['url'], link.get('page_type', ''))
        if not route:
            continue
        action, params = route
        if action == 'playpage':
            item(link['label'], plugin_url(action, **params), False, True, link['image'])
        else:
            item(link['label'], plugin_url(action, **params), True, art=link['image'])
    xbmcplugin.setPluginCategory(HANDLE, data['title'])
    xbmcplugin.setContent(HANDLE, 'videos')
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=True)


def play_page(path):
    data = nzos.page_links(path)
    if not data['videos']:
        raise nzos.NZOSError('No supported video is available on this page. It may be unavailable or use an external player; check nzonscreen.com.')
    if len(data['videos']) == 1:
        play(data['videos'][0]['video_id'], data['videos'][0]['label'], data['title'])
        return
    has_playlist = bool(nzos.programme_playlist(data['videos']))
    labels = ['Play all parts'] if has_playlist else []
    labels.extend(video_label(video) for video in data['videos'])
    selected = xbmcgui.Dialog().select(data['title'] or 'Choose video', labels)
    if has_playlist and selected == 0:
        # This page was opened as a playable item, so Kodi is currently waiting
        # for setResolvedUrl(). Starting Player.play() in that resolver can crash
        # Kodi on some platforms. End the resolver and start the playlist from a
        # separate, non-resolver plugin invocation instead.
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        xbmc.executebuiltin('RunPlugin(%s)' % plugin_url('playall', path=path))
    elif selected >= 0:
        video = data['videos'][selected - int(has_playlist)]
        play(video['video_id'], video['label'], data['title'])
    else:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())


def play_all(videos, page_title=''):
    playlist = xbmc.PlayList(xbmc.PLAYLIST_VIDEO)
    playlist.clear()
    for video in videos:
        params = {'video_id': video['video_id'], 'clip_label': video['label']}
        if page_title:
            params['page_title'] = page_title
        url = plugin_url('play', **params)
        li = xbmcgui.ListItem(label=video['label'])
        li.setProperty('IsPlayable', 'true')
        playlist.add(url, li)
    xbmc.Player().play(playlist)


def search_dialog():
    query = xbmcgui.Dialog().input('Search NZ On Screen', type=xbmcgui.INPUT_ALPHANUM)
    if query:
        # Render into the current directory invocation. Container.Update with
        # replace returns to the add-on root on some Kodi platforms.
        show_search(query, 1)
    else:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def filtered_search():
    dialog = xbmcgui.Dialog()
    query = dialog.input('Search NZ On Screen (optional)', type=xbmcgui.INPUT_ALPHANUM)
    data = nzos.filters()
    categories = data.get('categories', [])
    category_index = dialog.select('Category', ['All categories'] +
                                   [entry['display_name'] for entry in categories])
    if category_index < 0:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    category = categories[category_index - 1] if category_index else {}
    genres = data.get('genres', []) if category.get('allow_genre', True) else []
    decades = list(range(10 * (datetime.now().year // 10), 1909, -10))
    if not category.get('allow_decade', True):
        decades = []
    sorting = data.get('sort', [])
    genre_indexes = dialog.multiselect('Genres (optional)', [entry['display_name'] for entry in genres]) if genres else []
    decade_indexes = dialog.multiselect('Decades (optional)', [f'{year}s' for year in decades]) if decades else []
    sort_index = dialog.select('Sort results', [entry['display_name'] for entry in sorting]) if sorting else -1
    show_search(query.strip(), category=category.get('id', ''),
                genre=','.join(str(genres[index]['id']) for index in genre_indexes or []),
                decade=','.join(str(decades[index]) for index in decade_indexes or []),
                sort=sorting[sort_index]['id'] if sort_index >= 0 else '')


def search_result_to_item(result):
    label = result.get('title') or result.get('name') or result.get('display_name') or 'Untitled'
    path = result.get('html_url') or result.get('url') or result.get('path') or ''
    image = result.get('image') or result.get('thumbnail') or result.get('hero_image') or ''
    if isinstance(image, dict):
        image = (image.get('large') or image.get('thumbnail') or {})
        if isinstance(image, dict): image = image.get('url') or image.get('src') or ''
    if image: image = urllib.parse.urljoin(nzos.BASE + '/', image)
    if not path: return
    route = link_route(path, result.get('page_type', ''))
    if not route:
        return
    action, route_params = route
    context = None
    item_id = result.get('id') or result.get('itemId')
    item_type = (result.get('content_type') or result.get('itemType') or result.get('type')
                 or result.get('media_type_category'))
    watchlist_id = result.get('_watchlist_id')
    if watchlist_id:
        context = [('Remove from NZ On Screen watchlist',
                    'RunPlugin(%s)' % plugin_url('removewatchlist', item_id=watchlist_id))]
    elif item_id and item_type:
        context = [('Add to NZ On Screen watchlist',
                    'RunPlugin(%s)' % plugin_url('addwatchlist', item_id=item_id,
                                                  item_type=item_type))]
    item(label, plugin_url(action, **route_params), action != 'playpage', action == 'playpage', image,
         context=context)


def next_page_offset(data, page, offset):
    """The live API reports the number returned, including short final pages."""
    pagination = data.get('pagination') or {}
    size = int(pagination.get('page_size') or 0)
    count = len(data.get('results', []))
    if offset is None:
        offset = (page - 1) * size
    return offset + (count or size)


def show_search(query='', page=1, category='', genre='', decade='', sort='', offset=None):
    data = nzos.search(query, page, genre.split(',') if genre else None,
                       decade.split(',') if decade else None,
                       category.split(',') if ',' in category else category, sort)
    for result in data.get('results', []):
        search_result_to_item(result)
    pagination = data.get('pagination') or {}
    total = int(pagination.get('total_count') or 0)
    next_offset = next_page_offset(data, page, offset)
    total_pages = data.get('total_pages') or data.get('pages')
    has_next = data.get('next') or data.get('has_next') or (
        page < total_pages if total_pages else next_offset < total)
    if has_next:
        item('Next page', plugin_url('results', query=query, page=page + 1, category=category,
                                     genre=genre, decade=decade, sort=sort, offset=next_offset), True)
    xbmcplugin.setContent(HANDLE, 'videos')
    xbmcplugin.endOfDirectory(HANDLE)


def show_filters():
    data = nzos.filters()
    item('All titles', plugin_url('results'), True)
    for x in data.get('categories', []):
        item('Category: ' + x.get('display_name', str(x.get('id'))),
             plugin_url('results', category=x.get('id', '')), True)
    for x in data.get('genres', []):
        item('Genre: ' + x.get('display_name', str(x.get('id'))),
             plugin_url('results', genre=x.get('id', '')), True)
    current = 10 * (datetime.now().year // 10)
    for decade in range(current, 1909, -10):
        item('Decade: %ss' % decade, plugin_url('results', decade=decade), True)
    xbmcplugin.endOfDirectory(HANDLE)


def show_special_filters(kind):
    data = nzos.collection_filters() if kind == 'collection' else nzos.profile_filters()
    for entry in data.get('themes' if kind == 'collection' else 'categories', []):
        label = entry.get('display_name') or entry.get('label')
        value = entry.get('id') or entry.get('value')
        item(label, plugin_url('special', kind=kind, value=value), True)
    xbmcplugin.endOfDirectory(HANDLE)


def show_special(kind, value, page=1, offset=None):
    handlers = {'collection': nzos.collection_search, 'profile': nzos.profile_search,
                'interview': nzos.interview_search}
    data = handlers[kind](value, page)
    for result in data.get('results', []):
        search_result_to_item(result)
    pagination = data.get('pagination') or {}
    next_offset = next_page_offset(data, page, offset)
    if next_offset < int(pagination.get('total_count') or 0):
        item('Next page', plugin_url('special', kind=kind, value=value, page=page + 1, offset=next_offset), True)
    xbmcplugin.setContent(HANDLE, 'videos')
    xbmcplugin.endOfDirectory(HANDLE)


def play(video_id, clip_label='', page_title=''):
    if not xbmc.getCondVisibility('System.HasAddon(inputstream.adaptive)'):
        if not xbmcgui.Dialog().yesno('InputStream Adaptive required',
                                      'NZ On Screen uses Widevine DASH. Install InputStream Adaptive now?'):
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
        xbmc.executebuiltin('InstallAddon(inputstream.adaptive)', wait=True)
        if not xbmc.getCondVisibility('System.HasAddon(inputstream.adaptive)'):
            raise nzos.NZOSError('InputStream Adaptive could not be enabled. Install it from the Kodi repository and try again.')
    media = nzos.playback(video_id)
    li = xbmcgui.ListItem(path=media['manifest'])
    li.setContentLookup(False)
    li.setMimeType('application/dash+xml')
    li.setProperty('inputstream', 'inputstream.adaptive')
    li.setProperty('inputstream.adaptive.manifest_type', 'mpd')
    # NZOS DASH manifests offer several video representations but a single
    # audio representation. Keeping the chosen video representation fixed
    # avoids a startup quality switch that can make Kodi briefly resync/mute
    # the audio on some Android/HDMI devices.
    li.setProperty('inputstream.adaptive.stream_selection_type', 'fixed-res')
    li.setProperty('inputstream.adaptive.license_type', 'com.widevine.alpha')
    li.setProperty('inputstream.adaptive.license_key', media['license'])
    li.setArt({'poster': media['poster'], 'thumb': media['poster']})
    tag = li.getVideoInfoTag()
    title = page_title or media['title']
    if clip_label and clip_label.casefold() != title.casefold():
        title = title + ' — ' + clip_label
    tag.setTitle(title)
    tag.setPlot(media['plot'])
    tag.setDuration(media['duration'])
    try:
        progress = nzos.watching_progress(video_id)
        position = int(progress.get('position') or 0)
        if position > 0 and position < media['duration'] - 10:
            tag.setResumePoint(position, media['duration'])
            li.setProperty('StartOffset', str(position))
    except Exception:
        pass
    window = xbmcgui.Window(10000)
    window.setProperty('NZOS.VideoId', str(video_id))
    window.setProperty('NZOS.SessionId', media.get('session_id', ''))
    window.setProperty('NZOS.Manifest', media['manifest'])
    if media['subtitles']:
        li.setSubtitles(media['subtitles'])
    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def run():
    nzos.configure_session(SESSION_FILE)
    if ADDON.getSetting('save_password') != 'true':
        ADDON.setSetting('account_email', '')
        ADDON.setSetting('account_password', '')
    params = dict(urllib.parse.parse_qsl(sys.argv[2][1:] if len(sys.argv) > 2 else ''))
    action = params.get('action', 'root')
    try:
        offset = int(params['offset']) if 'offset' in params else None
        if action == 'root': root()
        elif action == 'account': account_menu()
        elif action == 'login': login_dialog()
        elif action == 'logout': logout_account()
        elif action == 'watchlist': show_watchlist()
        elif action == 'addwatchlist': change_my_list(params['item_id'], params.get('item_type', ''))
        elif action == 'removewatchlist': change_my_list(params['item_id'], remove=True)
        elif action == 'website': website_notice(params['url'])
        elif action == 'page':
            path = params.get('path', '/')
            route = link_route(path)
            if route and route[0] == 'search': search_dialog()
            elif route and route[0] == 'results': show_search(**route[1])
            else: show_page(path)
        elif action == 'playpage': play_page(params['path'])
        elif action == 'playall':
            data = nzos.page_links(params['path'])
            videos = nzos.programme_playlist(data['videos'])
            if not videos:
                raise nzos.NZOSError('This page has no continuous programme playlist.')
            play_all(videos, data['title'])
        elif action == 'play': play(params['video_id'], params.get('clip_label', ''), params.get('page_title', ''))
        elif action == 'search': search_dialog()
        elif action == 'filteredsearch': filtered_search()
        elif action == 'filters': show_filters()
        elif action == 'collectionfilters': show_special_filters('collection')
        elif action == 'profilefilters': show_special_filters('profile')
        elif action == 'special': show_special(params['kind'], params['value'], int(params.get('page', 1)), offset)
        elif action == 'results':
            show_search(params.get('query', ''), int(params.get('page', 1)), params.get('category', ''),
                        params.get('genre', ''), params.get('decade', ''), params.get('sort', ''), offset)
    except Exception as exc:
        xbmc.log('NZ On Screen error: %s' % exc, xbmc.LOGERROR)
        xbmcgui.Dialog().notification('NZ On Screen', str(exc), xbmcgui.NOTIFICATION_ERROR, 7000)
        if action in ('play', 'playpage'):
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        elif action in ('root', 'account', 'watchlist', 'page', 'search', 'filters', 'results',
                        'special', 'collectionfilters', 'profilefilters', 'filteredsearch'):
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
