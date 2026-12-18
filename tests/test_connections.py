import json
import sys
import textwrap
import httpx
from appling import connections
from appling.engines import environment


def executable(tmp_path,source):
    path=tmp_path/'engine';path.write_text('#!'+sys.executable+'\n'+textwrap.dedent(source));path.chmod(0o755)
    return str(path)


def test_codex_catalogue_uses_live_rpc_with_pagination_and_account(tmp_path):
    binary=executable(tmp_path,'''
        import sys,json
        for line in sys.stdin:
            m=json.loads(line);method=m.get('method');r={}
            if method=='initialized':continue
            if method=='account/read':r={'account':{'type':'chatgpt'},'requiresOpenaiAuth':True}
            if method=='model/list':
                r={'data':[{'model':'coder-two','isDefault':True}],'nextCursor':None} if m['params']['cursor'] else {'data':[{'model':'coder-one'},{'model':'hidden','hidden':True}],'nextCursor':'page-two'}
            print(json.dumps({'id':m['id'],'result':r}),flush=True)
    ''')
    result=connections.discover({'engine':'codex','binary':binary,'models':['manual-coder']})
    assert result['models']==['coder-one','coder-two','manual-coder']
    assert result['default_model']=='coder-two';assert result['state']=='ready'


def test_codex_runs_in_applings_own_codex_folder_never_the_desktop_apps(tmp_path,monkeypatch,codex_home_stays_temporary):
    # Codex saves each conversation in its home folder and the desktop app lists that folder.
    monkeypatch.setenv('CODEX_HOME',str(tmp_path/'personal'))
    seen=tmp_path/'seen.json'
    binary=executable(tmp_path,f'''
        import sys,json,os
        open({str(seen)!r},'w').write(json.dumps(os.environ.get('CODEX_HOME')))
        for line in sys.stdin:
            m=json.loads(line);method=m.get('method');r={{}}
            if method=='initialized':continue
            if method=='account/read':r={{'account':None,'requiresOpenaiAuth':True}}
            if method=='model/list':r={{'data':[{{'model':'coder'}}],'nextCursor':None}}
            print(json.dumps({{'id':m['id'],'result':r}}),flush=True)
    ''')
    result=connections.discover({'engine':'codex','binary':binary})
    assert json.loads(seen.read_text())==str(codex_home_stays_temporary)
    assert result['state']=='login_required' and 'Sign in to Codex' in result['message']
    assert environment()['CODEX_HOME']==str(codex_home_stays_temporary)


def test_codex_folder_defaults_under_the_appling_folder_and_is_private(tmp_path,monkeypatch):
    from appling.engines import codex_home, codex_login_command
    monkeypatch.delenv('APPLING_CODEX_HOME');monkeypatch.setenv('HOME',str(tmp_path));monkeypatch.setenv('USERPROFILE',str(tmp_path))
    home=codex_home()
    assert home==tmp_path/'.appling'/'codex' and home.is_dir()
    if sys.platform!='win32':assert home.stat().st_mode&0o077==0
    assert str(home) in codex_login_command() and 'codex login' in codex_login_command()


def test_codex_folder_starts_with_the_owners_model_and_approval_defaults_only(tmp_path,monkeypatch):
    import tomllib
    from appling.engines import codex_home
    personal=tmp_path/'personal';personal.mkdir()
    (personal/'config.toml').write_text('notify = ["hook"]\nmodel = "coder-9"\napprovals_reviewer = "auto_review"\n'
                                        '[mcp_servers.x]\ncommand = "x"\n[projects."/p"]\ntrust_level = "trusted"\n')
    monkeypatch.setenv('CODEX_HOME',str(personal));monkeypatch.setenv('APPLING_CODEX_HOME',str(tmp_path/'own'))
    config=tomllib.loads((codex_home()/'config.toml').read_text())
    assert config=={'model':'coder-9','approvals_reviewer':'auto_review'}
    (tmp_path/'own'/'config.toml').write_text('model = "mine"\n')   # the owner's later edits are kept
    codex_home();assert (tmp_path/'own'/'config.toml').read_text()=='model = "mine"\n'


def test_codex_sign_in_starts_codex_login_for_applings_folder(tmp_path,codex_home_stays_temporary):
    import time
    seen=tmp_path/'seen.json'
    binary=executable(tmp_path,f'''
        import sys,json,os
        open({str(seen)!r},'w').write(json.dumps([sys.argv[1:],os.environ.get('CODEX_HOME')]))
    ''')
    result=connections.codex_login({'engine':'codex','binary':binary})
    assert result['started'] and result['home']==str(codex_home_stays_temporary)
    for _ in range(100):
        if seen.exists():break
        time.sleep(0.05)
    assert json.loads(seen.read_text())==[['login'],str(codex_home_stays_temporary)]
    assert 'appling-sign-in.log' in result['message'] and 'codex login' in result['message']


def test_copilot_models_come_from_acp_session(tmp_path):
    binary=executable(tmp_path,'''
        import sys,json
        for line in sys.stdin:
            m=json.loads(line)
            r={'protocolVersion':1} if m['method']=='initialize' else {'models':{'availableModels':[{'modelId':'available-copilot-model'}],'currentModelId':'available-copilot-model'}}
            print(json.dumps({'id':m['id'],'result':r}),flush=True)
    ''')
    result=connections.discover({'engine':'copilot','binary':binary})
    assert result['models']==['available-copilot-model'];assert result['state']=='ready'


def test_claude_aliases_do_not_claim_account_catalogue_or_successful_login(tmp_path):
    binary=executable(tmp_path,"print('{\"loggedIn\":false}')")
    result=connections.discover({'engine':'claude-cli','binary':binary})
    assert result['state']=='login_required';assert result['source']=='documented_models'
    assert 'sonnet' in result['models'];assert 'claude auth login' in result['message']
    assert {'claude-sonnet-4-6','claude-opus-4-6'}<=set(result['models'])


def mock_http(monkeypatch,handler):
    original=httpx.Client
    monkeypatch.setattr(connections.httpx,'Client',lambda **kw:original(transport=httpx.MockTransport(handler),**kw))


def test_ollama_discovers_models_without_forwarding_openai_key(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','private-openai-key')
    def handler(request):
        assert request.url.path=='/v1/models';assert 'authorization' not in request.headers
        return httpx.Response(200,json={'data':[{'id':'local-code-model'}]})
    mock_http(monkeypatch,handler)
    result=connections.discover({'engine':'ollama','base_url':'http://127.0.0.1:11434','models':['saved-model']})
    assert result['models']==['local-code-model','saved-model'];assert result['state']=='ready'


def test_api_catalogue_auth_errors_are_visible_without_leaking_provider_body(monkeypatch):
    monkeypatch.setenv('CATALOG_KEY','private-key')
    mock_http(monkeypatch,lambda request:httpx.Response(401,json={'error':'private-key'}))
    result=connections.discover({'engine':'openai-compatible','api_key_env':'CATALOG_KEY','models':['manual-model']})
    assert result['state']=='error';assert 'Authentication' in result['message']
    assert 'private-key' not in json.dumps(result);assert result['models']==['manual-model']


def test_selected_api_model_is_requested_without_tools_or_project_data(monkeypatch):
    monkeypatch.setenv('TEST_MODEL_KEY','secret');captured=[]
    def handler(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200,json={'model':'resolved-model','choices':[{'message':{'content':'OK'}}]})
    mock_http(monkeypatch,handler)
    result=connections.test_connection({'engine':'openai-compatible','api_key_env':'TEST_MODEL_KEY'},'chosen-model')
    assert result['ok'];assert result['model']=='resolved-model'
    assert captured[0]['model']=='chosen-model';assert 'tools' not in captured[0]
    assert all('project' not in m['content'].lower() for m in captured[0]['messages'])


def test_missing_key_and_empty_model_fail_before_network(monkeypatch):
    monkeypatch.delenv('UNSET_TEST_KEY',raising=False)
    def fail(*args,**kwargs):raise AssertionError('No network call expected')
    monkeypatch.setattr(connections.httpx,'Client',fail)
    result=connections.test_connection({'engine':'openai-compatible','api_key_env':'UNSET_TEST_KEY'},'some-model')
    assert not result['ok'];assert 'UNSET_TEST_KEY' in result['message']
    result=connections.test_connection({'engine':'ollama'},'')
    assert not result['ok'];assert 'model' in result['message']


def test_claude_connection_test_disables_tools_and_session_persistence(tmp_path):
    binary=executable(tmp_path,'''
        import json,sys
        assert sys.argv[sys.argv.index('--tools')+1]==''
        assert '--no-session-persistence' in sys.argv
        print(json.dumps({'type':'result','result':'{"summary":"OK"}'}))
    ''')
    assert connections.test_connection({'engine':'claude-cli','binary':binary},'sonnet')['ok']


def test_copilot_token_is_passed_to_cli_environment(monkeypatch):
    monkeypatch.setenv('COPILOT_GITHUB_TOKEN','test-token')
    assert environment()['COPILOT_GITHUB_TOKEN']=='test-token'


def test_claude_plain_success_reports_actual_model_and_stdin_eof(tmp_path):
    binary=executable(tmp_path,'''
        import sys,json
        assert sys.stdin.read()==''
        assert sys.argv[sys.argv.index('--output-format')+1]=='json'
        assert '--permission-mode' not in sys.argv
        print(json.dumps({'type':'result','result':'OK','modelUsage':{'claude-sonnet-4-6':{'inputTokens':2}}}))
    ''')
    result=connections.test_connection({'engine':'claude-cli','binary':binary},'sonnet')
    assert result['ok'];assert result['model']=='claude-sonnet-4-6'


def test_claude_errors_from_stdout_are_actionable_and_redacted(tmp_path,monkeypatch):
    monkeypatch.setenv('ANTHROPIC_AUTH_TOKEN','private-test-credential')
    binary=executable(tmp_path,'''
        import os,json
        print(json.dumps({'type':'result','is_error':True,'errors':['Login expired for '+os.environ['ANTHROPIC_AUTH_TOKEN']+'; run claude auth login']}))
    ''')
    result=connections.test_connection({'engine':'claude-cli','binary':binary},'sonnet')
    assert not result['ok'];assert 'Login expired' in result['message']
    assert 'claude auth login' in result['message']
    assert 'private-test-credential' not in result['message'];assert '[REDACTED]' in result['message']


def test_claude_custom_config_used_for_both_login_and_inference(tmp_path,monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR',str(tmp_path/'my-login'))
    monkeypatch.setenv('CLAUDECODE','parent-session')
    binary=executable(tmp_path,'''
        import sys,os,json
        assert os.environ['CLAUDE_CONFIG_DIR'].endswith('my-login')
        assert 'CLAUDECODE' not in os.environ
        if 'auth' in sys.argv:print(json.dumps({'loggedIn':True}))
        else:print(json.dumps({'type':'result','result':'OK'}))
    ''')
    conn={'engine':'claude-cli','binary':binary}
    assert connections.discover(conn)['state']=='ready'
    assert connections.test_connection(conn,'sonnet')['ok']


def test_claude_pretty_printed_json_result_is_parsed_as_an_envelope(tmp_path):
    binary=executable(tmp_path,'''
        import json
        print(json.dumps({'type':'result','result':'OK','modelUsage':{'versioned-model':{}}},indent=2))
    ''')
    result=connections.test_connection({'engine':'claude-cli','binary':binary},'sonnet')
    assert result['ok'];assert result['model']=='versioned-model'


def test_readiness_check_names_a_missing_or_signed_out_program_and_never_blocks_on_doubt(tmp_path,monkeypatch):
    monkeypatch.setattr(connections,'_READY',{})
    missing=connections.not_ready({'engine':'codex','binary':str(tmp_path/'nowhere')})
    assert 'not installed' in missing and 'Sign in to Codex' in missing
    out=tmp_path/'out';out.mkdir()
    signed_out=executable(out,'import json\nprint(json.dumps({"loggedIn":False}))\n')
    reason=connections.not_ready({'engine':'claude-cli','binary':signed_out})
    assert 'not signed in' in reason and 'claude auth login' in reason
    # The owner signs in: the next check sees it at once, because only a ready answer is remembered.
    (out/'engine').write_text('#!'+sys.executable+'\nimport json\nprint(json.dumps({"loggedIn":True}))\n')
    assert connections.not_ready({'engine':'claude-cli','binary':signed_out}) is None
    odd=tmp_path/'odd';odd.mkdir()
    unclear=executable(odd,'import sys\nprint("some new status text")\nsys.exit(3)\n')
    assert connections.not_ready({'engine':'codex','binary':unclear}) is None
    assert connections.not_ready({'engine':'claude-cli','binary':unclear}) is None
    logged_out=tmp_path/'lo';logged_out.mkdir()
    assert 'not signed in' in connections.not_ready({'engine':'codex','binary':executable(logged_out,'import sys\nprint("Not logged in",file=sys.stderr)\nsys.exit(1)\n')})
    assert connections.not_ready({'engine':'ollama','base_url':'http://127.0.0.1:1'}) is None


def test_project_waits_with_a_plain_message_when_its_program_is_missing(tmp_path,monkeypatch):
    from appling.store import Store
    from appling.workflow import Workflow
    from test_workflow import wait_idle
    monkeypatch.setattr(connections,'_READY',{})
    store=Store(tmp_path/'state');pid=store.add(tmp_path/'app')['id']
    workflow=Workflow(store)   # the real engine runner, so the check applies
    try:
        settings=workflow.settings();settings['provider']='claude-cli'
        settings['connections']['claude-cli']['binary']=str(tmp_path/'nowhere')
        store.save_setting('ai',settings)
        workflow.submit(pid,'Build a counter');wait_idle(workflow,pid)
        state=store.get(pid)
        assert state['paused'] and state['attention']['reason']=='engine_setup'
        assert 'Claude Code CLI is not installed' in state['attention']['message']
        assert not store.inbox(pid)   # no "allow this program to edit" question for a program that cannot run
        assert not any(e['type'] in {'invocation','problem'} for e in store.events(pid))
        assert not any('FileNotFoundError' in m['content'] for m in store.messages(pid))
    finally:workflow.shutdown()
