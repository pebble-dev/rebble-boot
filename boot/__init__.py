try:
    import googleclouddebugger
    googleclouddebugger.enable()
except ImportError:
    pass

import time
import urllib.parse

import os

import requests

from flask import Flask, session, redirect, url_for, render_template, request, send_from_directory
import werkzeug
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_sslify import SSLify

from rws_common import otel

from .stage1 import init_app as init_stage1
from .stage2 import init_app as init_stage2
from .auth import rebble, init_app as init_auth
from .cobble import init_app as init_cobble
from .settings import config

app = Flask(__name__)
app.config.update(**config)


app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
otel.init_app(app, 'boot', sample_routes={}, keep_writes=True)
sslify = SSLify(app, skips = ['heartbeat'])
if not app.debug:
    app.config['PREFERRED_URL_SCHEME'] = 'https'
init_stage1(app)
init_stage2(app)
init_auth(app)
init_cobble(app)

@app.before_request
def before_request():
    otel.add_field("route", request.endpoint)
    if session.get('access_token'):
        otel.add_field("access_token", session['access_token'][-6:])

@app.route('/')
def index():
    if not session.get('access_token'):
        return redirect(url_for('auth.auth_start'))
    pebble_request = rebble.get('me/pebble/auth')

    platform = request.user_agent.platform

    is_ios = platform in ('iphone', 'ipad')
    is_android = (platform == 'android' or 'BB10' in request.user_agent.string)  # BB10 runs Pebble Android.
    os_path = ''
    if is_ios:
        os = 'ios'
        os_path = 'ios'
    elif is_android:
        os = 'android'
    else:
        os = 'pc'

    os_display = {
        'ios': 'iOS',
        'android': 'Android',
        'pc': 'PC',
    }

    url = url_for('stage2.boot_base', _external=True)
    new_path = urllib.parse.quote(f"{url}{os_path}?access_token={session['access_token']}&t={int(time.time())}", safe='')

    link = f"pebble://custom-boot-config-url/{new_path}"

    return render_template('get-started.html', os=os, os_display=os_display[os], base=f"boot.{config['DOMAIN_ROOT']}",
                           link=link, name=pebble_request.data['name'])

@app.route('/static/<path:path>')
def send_static(path):
    return send_from_directory('static', path)

@app.route('/logout')
def logout():
    session['access_token'] = None
    return send_from_directory('templates', 'logged-out.png', mimetype='image/png', cache_timeout=0, add_etags=False)

@app.route('/heartbeat')
@app.route('/boot/heartbeat')
def heartbeat():
    return 'ok'

