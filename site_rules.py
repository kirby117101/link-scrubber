"""Site knowledge the maintained lists (ClearURLs, AdGuard) leave out. Data only; no network access.

Sources checked on 2026-12-09: Brave's query filter list, Firefox's query stripping list, Neat URL's
default parameters and ClearURLs' "won't include" issue (fields some pages need). Every entry is a name
or an address shape, never a value.
"""
from dataclasses import dataclass
import re

# Names that are tracking wherever they appear (mail tools, ad networks and analytics), from Brave's and
# Firefox's query stripping lists and Neat URL's campaign categories.
TRACKERS = frozenset(
    'utm_source utm_medium utm_campaign utm_term utm_content utm_id gclid dclid fbclid msclkid ttclid _gl wbraid '
    'gbraid mc_cid mc_eid igshid mkt_tok _hsenc _hsmi yclid twclid li_fat_id '
    'bbeml et_rid et_cid pk_cid sc_customer sc_eh sc_uid sc_cid sfmc_id sfmc_activityid ss_email_id syclid vgo_ee '
    'ymclid ysclid elqtrack nr_email_referer wt_mc_o wt.mc_ev wt.mc_id wt.srch mbid ncid soc_src soc_trk '
    'tt_content tt_medium spjobid spmailingid spreportid spuserid trkcampaign _kx _ke _bta_tid _bta_c '
    'oly_anon_id oly_enc_id vero_id vero_conv __s rb_clickid wickedid unicorn_click_id bsft_clkid bsft_uid '
    'ml_subscriber ml_subscriber_hash at_recipient_id at_recipient_list sms_click sms_source sms_uph gad_source '
    'gclsrc srsltid ef_id s_kwcid pi_ad_id epik sccid rdt_cid _branch_match_id _branch_referrer _bhlid'.split())
TRACKER_PREFIXES = ('utm_', 'pk_', 'mtm_', 'itm_', 'stm_', 'oft_', 'at_custom', 'sc_campaign', 'sc_channel',
                    'sc_content', 'sc_country', 'sc_geo', 'sc_medium', 'sc_outcome', '__hs')

# Session IDs put in addresses by forum and shop software (phpBB, vBulletin, Java and PHP servers): they tie a
# link to whoever copied it. sid and s count only with a 32-character hex value, as those programs make them.
SESSION_IDS = frozenset('phpsessid jsessionid aspsessionid cfid cftoken sessid'.split())
HEX_SESSION_NAMES = frozenset({'sid', 's'})
HEX_SESSION = re.compile(r'[0-9a-f]{32}', re.I)

# Tracking only on these sites: elsewhere the same names (si, t, ref, context...) can pick the content.
SITE_TRACKERS = (
    (r'(?:(?:www|m|music)\.)?youtube\.com|youtu\.be', 'si pp feature ab_channel attr_tag'),
    (r'open\.spotify\.com', 'si context nd dlsi pi'),
    (r'(?:www\.)?instagram\.com', 'igsh igshid'),
    (r'(?:(?:www|mobile)\.)?(?:x|twitter)\.com', 's t ref_src ref_url cxt'),
    (r'(?:(?:www|vm|m)\.)?tiktok\.com', '_r _t is_from_webapp sender_device sender_web_id share_item_id '
                                        'share_app_id share_link_id share_iid is_copy_url checksum u_code '
                                        'tt_from timestamp user_id sec_user_id web_id source'),
    (r'(?:(?:www|old|new)\.)?reddit\.com', 'share_id'),
    (r'(?:(?:www|maps)\.)?google\.[a-z]{2,3}(?:\.[a-z]{2})?', 'g_ep entry sclient client ust ei ved sei gws_rd'),
    (r'maps\.app\.goo\.gl', 'g_st'),
    (r'(?:docs|drive)\.google\.com', 'usp'),
    (r'(?:[a-z]{2,3}\.)?(?:www\.)?linkedin\.com', 'rcm trk trkemail trackingid refid lipi ebp lgcta lgtemp '
                                                 'midsig midtoken recommendedflavor alternatechannel'),
    (r'(?:(?:www|m|web|l)\.)?facebook\.com', 'mibextid rdid share_url hrc __tn__ __cft__[0] sfnsn'),
    (r'(?:www\.)?threads\.(?:net|com)', 'xmt slof'),
    (r'(?:www\.)?snapchat\.com', 'share_id sc_referrer sc_ua'),
    (r'(?:www\.)?nytimes\.com', 'ugrp sgrp referringsource partner'),
    (r'(?:[a-z0-9-]+\.)?substack\.com', 'publication_id post_id isfreemail triedredirect r'),
    (r'(?:www\.)?netflix\.com', 's trkid tctx trackid'),
    (r'(?:www\.)?bing\.com', 'pq'),
    (r'(?:music|apps|podcasts|books|tv)\.apple\.com', 'ct uo ls pt mt itsct itscg'),
    (r'(?:www\.)?amazon\.[a-z.]+', 'store_ref'),
)
SITE_TRACKERS = tuple((re.compile(host), frozenset(names.split())) for host, names in SITE_TRACKERS)

# Fields that open a page someone shared on purpose (a gift article, a shared file). Kept even where a list
# calls the name tracking, because removing them breaks the link.
ACCESS_FIELDS = frozenset('rlkey resourcekey unlocked_article_code pwapi_token gift giftcode'.split())
SITE_ACCESS_FIELDS = (
    (re.compile(r'(?:www\.)?wsj\.com'), frozenset({'st'})),                 # WSJ gift links
    (re.compile(r'(?:www\.)?dropbox\.com'), frozenset({'st', 'dl', 'raw'})),
    (re.compile(r'(?:www\.)?medium\.com|[a-z0-9-]+\.medium\.com'), frozenset({'sk'})),  # Medium friend links
)

# Affiliate fields on these sites (tie the click to whoever shared it).
SITE_AFFILIATE = (
    (re.compile(r'(?:music|apps|podcasts|books|tv)\.apple\.com'), frozenset({'at'})),
)

# Common page fields kept on sites the lists do not cover (their dates, guests and variants pick the page).
EXTRA_KEEP_UNKNOWN = frozenset('checkin checkout check_in check_out adults children guests infants pets rooms '
                               'no_rooms group_adults group_children date dates from to dl raw'.split())


@dataclass(frozen=True)
class ProductRule:
    """A page whose address alone identifies it: every field after it is dropped except `keep`."""
    site: str
    host: re.Pattern
    path: re.Pattern
    keep: frozenset = frozenset()
    rewrite: str | None = None    # e.g. '/itm/{item}': rebuild the path from named groups
    what: str = 'the page address'

    def match(self, host, path):
        if not self.host.fullmatch(host):
            return None
        found = self.path.fullmatch(path)
        if found is None:
            return None
        return self.rewrite.format(**found.groupdict()) if self.rewrite else path


def _rule(site, host, path, keep='', rewrite=None, what='the page address'):
    return ProductRule(site, re.compile(host), re.compile(path, re.I), frozenset(keep.split()), rewrite, what)


# Amazon is handled in cleaner.py (its title slug and /ref= segment have their own rules).
PRODUCT_RULES = (
    _rule('eBay', r'(?:(?:www|m)\.)?ebay\.(?:com|ca|co\.uk|ie|de|fr|it|es|nl|at|ch|be|pl|com\.au|com\.hk|com\.sg'
                  r'|com\.my|ph)',
          r'/itm/(?:[^/]+/)?(?P<item>[0-9]{9,15})(?:/.*)?', 'var', '/itm/{item}', '/itm/ and the item number'),
    _rule('Walmart', r'(?:www\.)?walmart\.(?:com|ca)', r'/ip/(?:[^/]+/)?[0-9]+/?', what='/ip/ and the item number'),
    _rule('Target', r'(?:www\.)?target\.com', r'/p/(?:[^/]+/)?-/A-[0-9]+', what='/p/ and the A- number'),
    _rule('Best Buy', r'(?:www\.)?bestbuy\.(?:com|ca)', r'/site/(?:[^/]+/)?[0-9]+\.p', 'skuid',
          what='/site/ and the SKU'),
    _rule('Home Depot', r'(?:www\.)?homedepot\.(?:com|ca)', r'/p/(?:[^/]+/)?[0-9]+/?', what='/p/ and the item number'),
    _rule('Newegg', r'(?:www\.)?newegg\.(?:com|ca)', r'/(?:[^/]+/)?p/[A-Z0-9-]+', 'item', what='/p/ and the item code'),
    _rule('Etsy', r'(?:www\.)?etsy\.com', r'(?:/[a-z]{2}(?:-[a-z]{2})?)?/listing/[0-9]+(?:/[^/]*)?',
          'variation0 variation1', what='/listing/ and the listing number'),
    _rule('AliExpress', r'(?:[a-z]+\.)?aliexpress\.(?:com|us|ru)', r'/item/[0-9]+\.html',
          what='/item/ and the item number'),
    _rule('Temu', r'(?:www\.)?temu\.com', r'/[^/]*-g-[0-9]+\.html', what='the goods number in the address'),
    _rule('Temu', r'(?:www\.)?temu\.com', r'/goods\.html', 'goods_id', what='goods_id'),
    _rule('Temu', r'(?:www\.)?temu\.com', r'/ul/kuiper/[^/]+\.html', 'subj goods_id',
          what='goods_id'),
    _rule('Shein', r'(?:[a-z]{2}\.|www\.|m\.)?shein\.com', r'/[^/]*-p-[0-9]+(?:-cat-[0-9]+)?\.html',
          what='the product number in the address'),
    _rule('TikTok', r'(?:(?:www|m)\.)?tiktok\.com', r'/@[^/]+/(?:video|photo)/[0-9]+/?', what='the video number'),
    _rule('LinkedIn', r'(?:[a-z]{2,3}\.|www\.)?linkedin\.com', r'/jobs/view/[0-9]+/?', what='the job number'),
    _rule('Pinterest', r'(?:[a-z]{2}\.|www\.)?pinterest\.(?:com|ca|co\.uk|de|fr|es|it|com\.au|com\.mx)',
          r'/pin/[0-9]+/?', what='the pin number'),
    _rule('X', r'(?:(?:www|mobile)\.)?(?:x|twitter)\.com', r'/[A-Za-z0-9_]+/status/[0-9]+(?:/photo/[0-9])?/?',
          what='the post number'),
    _rule('Instagram', r'(?:www\.)?instagram\.com', r'/(?:[A-Za-z0-9_.]+/)?(?:p|reel|reels|tv)/[A-Za-z0-9_-]+/?',
          'img_index', what='the post code'),
    _rule('Airbnb', r'(?:www\.)?airbnb\.(?:com|ca|co\.uk|de|fr|es|it|com\.au|ie|mx)', r'/rooms/[0-9]+/?',
          'check_in check_out guests adults children infants pets', what='the room number'),
    _rule('Booking.com', r'(?:www\.)?booking\.com', r'/hotel/[a-z]{2}/[^/]+\.html',
          'checkin checkout group_adults group_children no_rooms age', what='the hotel page'),
    _rule('Steam', r'store\.steampowered\.com', r'/app/[0-9]+(?:/[^/]*)?/?', what='the app number'),
    _rule('App Store', r'apps\.apple\.com', r'/[a-z]{2}/app/(?:[^/]+/)?id[0-9]+', what='the app number'),
    _rule('Apple Music', r'music\.apple\.com', r'/[a-z]{2}/(?:album|playlist|song|music-video)/(?:[^/]+/)?[^/]+',
          'i', what='the album or song address'),
    _rule('Spotify', r'open\.spotify\.com', r'(?:/intl-[a-z]{2}(?:-[a-z]{2})?)?/(?:track|album|playlist|artist|episode|show)'
                     r'/[A-Za-z0-9]{22}', 't', what='the Spotify code'),
    _rule('Zillow', r'(?:www\.)?zillow\.com', r'/homedetails/[^/]+/[0-9]+_zpid/?', what='the home number'),
    _rule('Yelp', r'(?:www\.|m\.)?yelp\.(?:com|ca|co\.uk)', r'/biz/[^/]+', 'hrid', what='the business page'),
)

# Click-tracking redirects from mail tools: the destination is hidden in an opaque code, so nothing can be
# removed without breaking the link, and this project never opens links to find out where they go.
CLICK_TRACKER_HOST = re.compile(
    r'(?:[a-z0-9-]+\.)*(?:list-manage\.com|ct\.sendgrid\.net|sendgrid\.net|hubspotlinks\.com|hubspotemail\.net'
    r'|mandrillapp\.com|mailchi\.mp|links\.[a-z0-9-]+\.[a-z.]+|clicks\.[a-z0-9-]+\.[a-z.]+'
    r'|click\.[a-z0-9.-]+|email\.[a-z0-9-]+\.[a-z.]+|trk\.[a-z0-9.-]+|track\.[a-z0-9.-]+|e\.[a-z0-9-]+\.[a-z.]+'
    r'|t\.[a-z0-9-]+\.[a-z.]+|em\.[a-z0-9-]+\.[a-z.]+|go\.[a-z0-9-]+\.[a-z.]+|url\d*\.[a-z0-9.-]+)')
CLICK_TRACKER_PATH = re.compile(r'(?:^|/)(?:click|clicks|track|tracking|redirect|redir|ls|wf|ss|c|l|r|e)(?:/|$)', re.I)

# Short links hide their destination; they are left as they are (nothing is ever opened to expand them).
SHORTENERS = re.compile(
    r'(?:www\.)?(?:a\.co|amzn\.to|amzn\.eu|ebay\.us|bit\.ly|tinyurl\.com|t\.co|lnkd\.in|goo\.gl|maps\.app\.goo\.gl'
    r'|spoti\.fi|spotify\.link|etsy\.me|a\.aliexpress\.com|s\.click\.aliexpress\.com|vm\.tiktok\.com'
    r'|vt\.tiktok\.com|redd\.it|ow\.ly|buff\.ly|is\.gd|cutt\.ly|rebrand\.ly|shorturl\.at|tiny\.cc|t\.ly|dlvr\.it'
    r'|fb\.me|on\.fb\.me|apple\.co|temu\.to|shope\.ee|b23\.tv|pin\.it|ebay\.to)')

# Redirect pages that carry their destination in a field other than the usual url/u/redirect names.
REDIRECT_ENDPOINTS = (
    (re.compile(r'(?:www\.)?google\.[a-z]{2,3}(?:\.[a-z]{2})?'), re.compile(r'/url'), frozenset({'q', 'url'})),
    (re.compile(r'(?:(?:www|m)\.)?youtube\.com'), re.compile(r'/redirect'), frozenset({'q'})),
    (re.compile(r'steamcommunity\.com'), re.compile(r'/linkfilter/?'), frozenset({'url', 'u'})),
    (re.compile(r'away\.vk\.com'), re.compile(r'/away\.php'), frozenset({'to'})),
    (re.compile(r'(?:www\.)?linkedin\.com'), re.compile(r'/redir/redirect/?'), frozenset({'url'})),
    (re.compile(r'out\.reddit\.com'), re.compile(r'/.*'), frozenset({'url'})),
)

# Web apps whose fields pick what the page shows (a sheet tab, a file, a line): only fields the lists name
# as tracking are removed there, never unknown ones.
APP_HOSTS = re.compile(
    r'(?:docs|drive|calendar|mail|meet|sites|forms|photos|keep|script)\.google\.com|forms\.gle|(?:www\.)?github\.com'
    r'|gist\.github\.com|(?:www\.)?gitlab\.com|[a-z0-9-]+\.atlassian\.net|(?:www\.)?notion\.so|[a-z0-9-]+\.notion\.site'
    r'|(?:www\.)?figma\.com|[a-z0-9-]+\.sharepoint\.com|onedrive\.live\.com|1drv\.ms|(?:[a-z0-9]+\.)?zoom\.us'
    r'|teams\.microsoft\.com|teams\.live\.com|outlook\.(?:live|office|office365)\.com|(?:www\.)?canva\.com'
    r'|(?:www\.)?overleaf\.com|(?:www\.)?dropbox\.com|app\.box\.com|[a-z0-9-]+\.box\.com|(?:www\.)?icloud\.com'
    r'|(?:www\.)?airtable\.com|(?:www\.)?trello\.com|app\.slack\.com|[a-z0-9-]+\.slack\.com|discord\.com')

# Default: every field goes. These are the exceptions, fields a page needs to show the same thing (a search,
# a video, a map, a variant). Global names first, then names that pick content only on their own site.
# Sources: Google Maps URLs reference (developers.google.com/maps/documentation/urls), YouTube's URL and embed
# fields, eBay's search fields (_nkw and friends, as documented by search-result APIs), the ClearURLs
# "won't include" issue (Amazon psc, Google hl, AliExpress pvid, Facebook comment_id/fbid), and the links in
# LINK-CORPUS.tsv.
KEEP_GLOBAL = frozenset(
    'q query search s id p page page_id v variant sku product product_id item item_id article article_id post '
    'post_id story_id lang hl locale start offset sort tab view tag category cat color author format type'.split())
SITE_KEEP = (
    (r'(?:(?:www|m|music)\.)?youtube\.com|youtube-nocookie\.com|youtu\.be',
     'v list index t start end search_query sp time_continue'),
    (r'(?:(?:www|maps)\.)?google\.[a-z]{2,3}(?:\.[a-z]{2})?',
     'tbm tbs udm num gl lr safe as_q as_epq as_oq as_eq as_sitesearch cid ll z ftid api query query_place_id '
     'origin origin_place_id destination destination_place_id travelmode dir_action waypoints '
     'waypoint_place_ids avoid map_action center zoom basemap layer viewpoint pano heading pitch fov place_ids '
     'saddr daddr dirflg ceid authuser pg'),
    (r'(?:www\.)?bing\.com|(?:www\.|html\.)?duckduckgo\.com|(?:www\.)?kagi\.com|search\.brave\.com'
     r'|(?:www\.)?startpage\.com|search\.yahoo\.com|(?:www\.)?ecosia\.org', 'first ia iax kl df'),
    (r'(?:(?:www|m)\.)?ebay\.[a-z.]+', '_nkw _sacat _sop _pgn _ipg _udlo _udhi _salic _sasl _saslop _dmd _stpos '
                                       '_blrs _ssn _oac _fsrp lh_itemcondition lh_prefloc lh_bin lh_auction lh_sold '
                                       'lh_complete lh_freeshipping lh_bo lh_located rt store_name var'),
    (r'(?:(?:www|smile|m)\.)?amazon\.[a-z.]+', 'k i rh node bbn low-price high-price field-keywords keywords '
                                                'asin isbn nodeid'),
    (r'(?:www\.)?walmart\.(?:com|ca)', 'facet min_price max_price affinityoverride selected'),
    (r'(?:www\.)?target\.com', 'searchterm nao n'),
    (r'(?:www\.)?bestbuy\.(?:com|ca)', 'st cp skuid qp'),
    (r'(?:www\.)?etsy\.com', 'explicit min max ship_to locationquery is_merch_library'),
    (r'(?:[a-z]{2,3}\.)?aliexpress\.(?:com|us|ru)', 'searchtext pvid sku_id'),
    (r'(?:(?:www|old|new|np|m)\.)?reddit\.com', 'context t restrict_sr'),
    (r'(?:(?:www|mobile)\.)?(?:x|twitter)\.com', 'f'),
    (r'(?:(?:www|m|web|mbasic)\.)?facebook\.com', 'story_fbid fbid set comment_id reply_comment_id substory_index'),
    (r'(?:[a-z]{2,3}\.)?(?:www\.)?linkedin\.com', 'currentjobid keywords location geoid'),
    (r'(?:(?:www|m)\.)?twitch\.tv', 't'),
    (r'open\.spotify\.com', 't'),
    (r'(?:www\.)?netflix\.com', 'jbv clip vlang'),
    (r'(?:(?:www|player)\.)?vimeo\.com', 'h'),
    (r'(?:podcasts|music|books|apps|tv)\.apple\.com', 'i l'),
    (r'maps\.apple\.com', 'll q address auid sll z t daddr saddr dirflg near'),
    (r'(?:www\.)?openstreetmap\.org', 'mlat mlon'),
    (r'(?:www\.)?waze\.com', 'll navigate'),
    (r'store\.steampowered\.com|steamcommunity\.com', 'l'),
    (r'[a-z]{2,3}\.(?:m\.)?wikipedia\.org|[a-z]{2,3}\.(?:m\.)?wiktionary\.org', 'title oldid diff curid action uselang section'),
    (r'(?:www\.)?(?:stackoverflow|superuser|serverfault|askubuntu)\.com|[a-z0-9-]+\.stackexchange\.com',
     'answertab noredirect'),
    (r'news\.ycombinator\.com', 'next'),
    (r'(?:[a-z]{2}\.|www\.)?indeed\.com', 'jk vjk l'),
    (r'(?:www\.)?zillow\.com', 'searchquerystate'),
    (r'(?:www\.)?craigslist\.org', 'query'),
)
SITE_KEEP = tuple((re.compile(host), frozenset(names.split())) for host, names in SITE_KEEP)

# Pages whose fields carry a sign-in, a payment, an invitation or a download: leave unknown fields alone so
# the link keeps working (only fields a list names as tracking go). Checked against the path, case ignored.
KEEP_ALL_PATH = re.compile(
    r'(?:^|/)(?:log-?in|sign-?in|sign-?up|oauth2?|authorize|auth|sso|saml|verify|verification|confirm|reset'
    r'|password|activate|unsubscribe|invite|invitation|join|checkout|pay|payment|download|share)(?:[/._-]|$)', re.I)

# Payment and money apps: their fields carry who is paid and how much.
PAYMENT_HOSTS = re.compile(
    r'(?:www\.)?(?:paypal\.com|paypal\.me|venmo\.com|cash\.app|wise\.com|revolut\.me)'
    r'|(?:checkout|buy|billing|invoice)\.stripe\.com|square\.link|[a-z0-9-]+\.square\.site')
