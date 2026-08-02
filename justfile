# PUBLIC kit-synced modules: UpAgent work dispatch, Herdr transport tools, and run control.
import '.shared-llm/public/extensions/common/upagent/justfile'
import '.shared-llm/public/extensions/common/herdr/justfile'
import '.shared-llm/public/extensions/common/runner/justfile'

ENGINE_REPO_PATH := env_var_or_default("ENGINE_REPO_PATH", "../aws-execution-engine")
# ref 4353245 - iac-ci remote executor consistency naming
IAC_CI_PROJECT := env_var_or_default("IAC_CI_PROJECT", "iac-ci")
# ref 4353245 - iac-ci remote executor consistency naming
export TF_VAR_project_name := IAC_CI_PROJECT
IAC_CI_TARGET_ACCOUNT_IDS := env_var_or_default("IAC_CI_TARGET_ACCOUNT_IDS", "")
install target_account_ids=IAC_CI_TARGET_ACCOUNT_IDS:
    @target_account_ids='{{target_account_ids}}'; if [ -z "$target_account_ids" ]; then echo "Error: target_account_ids is required (example: IAC_CI_TARGET_ACCOUNT_IDS='[\"123456789012\"]' just install)." >&2; exit 1; fi
    @just foundation
    @just engine
    @just deploy '{{target_account_ids}}'
    @echo "Foundation, engine, and deploy complete. Follow deferred AWS gates before production use."
foundation:
    terraform -chdir=infra/foundation init && terraform -chdir=infra/foundation apply
engine:
    @if [ ! -f "{{ENGINE_REPO_PATH}}/justfile" ] || ! just --justfile "{{ENGINE_REPO_PATH}}/justfile" --list >/dev/null 2>&1; then echo "engine justfile not present yet; see deferred gates" >&2; exit 1; fi
    just --justfile "{{ENGINE_REPO_PATH}}/justfile" install
deploy target_account_ids=IAC_CI_TARGET_ACCOUNT_IDS:
    @target_account_ids='{{target_account_ids}}'; if [ -z "$target_account_ids" ]; then echo "Error: target_account_ids is required (example: IAC_CI_TARGET_ACCOUNT_IDS='[\"123456789012\"]' just deploy). Register target accounts and re-apply the hub stack." >&2; exit 1; fi; terraform -chdir=infra/deploy init && terraform -chdir=infra/deploy apply -var "target_account_ids=$target_account_ids"
register-repo *ARGS:
    @if [ -n "{{ARGS}}" ]; then ./scripts/register_repo.sh {{ARGS}}; else ./scripts/register_repo.sh --help; fi
register-account *ARGS:
    @if [ -n "{{ARGS}}" ]; then ./scripts/register_account.sh {{ARGS}}; else ./scripts/register_account.sh --help; fi
create-webhook *ARGS:
    @if [ -n "{{ARGS}}" ]; then ./scripts/create_webhook.sh {{ARGS}}; else ./scripts/create_webhook.sh --help; fi
update: engine deploy
teardown:
    terraform -chdir=infra/deploy destroy && terraform -chdir=infra/foundation destroy
test:
    cp "{{ENGINE_REPO_PATH}}/aws_exe_sys/common/payload.py" docker/engine_ref/payload.py && docker build --build-arg EXTRA_CA_CERT="{{env_var_or_default('EXTRA_CA_CERT', 'docker/certs/extra-ca.crt.optional')}}" -f docker/Dockerfile.test -t iac-ci-test . && docker run --rm iac-ci-test tests/ -v --tb=short
