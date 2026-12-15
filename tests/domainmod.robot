*** Settings ***
Library    SSHLibrary

*** Variables ***
# Any resolvable-looking name: the schema demands a dot, nothing resolves it.
${TEST_HOST}    domainmod.ns8-ci.test
${ADMIN_USER}    admin
${ADMIN_PASSWORD}    Nethesis,1234
${ADMIN_EMAIL}    admin@example.org

*** Test Cases ***
Check if domainmod is installed correctly
    ${output}  ${rc} =    Execute Command    add-module ${IMAGE_URL} 1
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    &{output} =    Evaluate    ${output}
    Set Suite Variable    ${module_id}    ${output.module_id}

Check if domainmod can be configured
    # The administrator account lets configure-module run DomainMOD's web installer,
    # so the public installer is never left open.
    ${rc} =    Execute Command
    ...    api-cli run module/${module_id}/configure-module --data '{"host":"${TEST_HOST}","http2https":false,"lets_encrypt":false,"admin_username":"${ADMIN_USER}","admin_email":"${ADMIN_EMAIL}","admin_password":"${ADMIN_PASSWORD}"}'
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0

Check if domainmod configuration reads back
    ${output}  ${rc} =    Execute Command    api-cli run module/${module_id}/get-configuration --data '{}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    ${config} =    Evaluate    json.loads('''${output}''')    modules=json
    Should Be Equal    ${config}[host]    ${TEST_HOST}
    Should Be True    ${config}[installed]

Check if domainmod works as expected
    ${rc} =    Execute Command    bash -c 'for i in $(seq 1 60); do curl -k -s -o /dev/null -f --resolve ${TEST_HOST}:443:127.0.0.1 https://${TEST_HOST}/ && exit 0; sleep 5; done; exit 1'
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0

Check if domainmod exports CMDB assets
    # Runs the real DomainMOD schema queries inside mariadb-app even when the
    # inventory is empty, and checks the contract metadata and registration.
    ${output}  ${rc} =    Execute Command    api-cli run module/${module_id}/export-cmdb --data '{}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    ${payload} =    Evaluate    json.loads('''${output}''')    modules=json
    Should Be Equal    ${payload}[schema_version]    1.0
    Should Be Equal    ${payload}[source][provider]    domainmod
    Should Be Equal    ${payload}[source][module_id]    ${module_id}
    Should Be Equal    ${payload}[source][agent_id]    module/${module_id}
    Should Be Empty    ${payload}[suppliers]
    ${output}  ${rc} =    Execute Command    runagent -m ${module_id} python3 -c 'import agent,os; r=agent.redis_connect(use_replica=True); aid="module/"+os.environ["MODULE_ID"]; print(bool(r.sismember(aid+"/roles/cmdbreader","export-cmdb")), r.hget(aid+"/srv/api/cmdb-source","provider"), r.hget(aid+"/srv/api/cmdb-source","schema_version"), r.hget(aid+"/srv/api/cmdb-source","api"))'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    Should Be Equal    ${output}    True domainmod 1.0 actions

Check if domainmod is removed correctly
    ${rc} =    Execute Command    remove-module --no-preserve ${module_id}
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
