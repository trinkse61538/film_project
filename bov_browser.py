"""Optional normal-browser rendering of an already permitted public BOV detail.
Never used to bypass missing robots, blocking, login, or rate limits. No API extraction.
"""
from urllib.parse import urlsplit
from revenue import Blocked,SourceError


def render_detail(url,robot,agent):
    try:
        from playwright.sync_api import sync_playwright,Error,TimeoutError
    except ImportError as exc:
        raise SourceError('browser dependency missing') from exc
    if urlsplit(url).netloc!='boxofficevietnam.com' or not robot.can_fetch(agent,url):raise Blocked('browser URL not permitted')
    blocked=[]; count=0
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(user_agent=agent,service_workers='block',accept_downloads=False)
            page=ctx.new_page()
            def route(r):
                nonlocal count
                q=r.request; u=q.url; parsed=urlsplit(u)
                # No third-party calls, non-GET operations, tracking, or private/auth routes.
                if (parsed.scheme!='https' or parsed.netloc!='boxofficevietnam.com' or q.method!='GET' or not robot.can_fetch(agent,u) or any(x in parsed.path.lower() for x in ('/login','/signin','/account','/register','/auth','/payment','/checkout')) or count>=40 or q.resource_type in ('image','font','media','websocket')):
                    r.abort();return
                if q.is_navigation_request() and u.rstrip('/')!=url.rstrip('/'):
                    r.abort();return
                count+=1;r.continue_()
            def response(r):
                if r.status in (401,403,429,451):blocked.append(r.status)
            page.route('**/*',route);page.on('response',response)
            try:
                res=page.goto(url,wait_until='domcontentloaded',timeout=20000)
                if res is None or res.status!=200:
                    if res and res.status in (401,403,429,451):raise Blocked('browser HTTP '+str(res.status))
                    raise SourceError('browser document unavailable')
                page.wait_for_selector('h1',state='visible',timeout=10000)
                if blocked:raise Blocked('browser HTTP '+str(blocked[0]))
                if page.url.rstrip('/')!=url.rstrip('/'):raise SourceError('browser unexpected navigation')
                return page.content()
            except (Error,TimeoutError) as exc:
                if blocked:raise Blocked('browser HTTP '+str(blocked[0])) from exc
                raise SourceError('browser render unavailable') from exc
        finally:browser.close()
