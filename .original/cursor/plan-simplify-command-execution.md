# Plan: Simplify Command Execution with Intermediate Scripts

## Overview
Refactor command execution to use intermediate bash scripts instead of executing commands one-by-one via subprocess. This will simplify the codebase, improve performance, and make debugging easier.

## Current State Analysis

### Lambda Context
- **Location**: `deployment/2-lambda-and-codebuild-executors/lambda/iac-ci-executors/iac_ci/exec_log_s3.py`
- **Current approach**: `ShellOut.exec_cmds()` loops through commands and executes each via `subprocess.Popen()`
- **Issues**:
  - Multiple subprocess calls (one per command)
  - Complex error handling per command
  - Output captured individually
  - Performance overhead from process spawning

### CodeBuild Context
- **Location**: `src/iac_ci/helper/resource/codebuild.py`
- **Current approach**: Commands are written to buildspec YAML
- **Status**: Already uses script-like approach, but could be unified

## Proposed Solution

### Core Concept
Instead of executing commands one-by-one, generate a bash script containing all commands for a phase (prebuild, build, postbuild) and execute it once.

### Benefits
1. **Performance**: Single subprocess call instead of many
2. **Simplicity**: Less Python subprocess management code
3. **Error Handling**: Native bash `set -e` for automatic failure
4. **Debugging**: Can view entire script before execution
5. **Logging**: Unified output stream
6. **Maintainability**: Easier to understand and modify

## Implementation Plan

### Phase 1: Update ShellOut.exec_cmds() Method

**File**: `deployment/2-lambda-and-codebuild-executors/lambda/iac-ci-executors/iac_ci/exec_log_s3.py`

**Changes**:
1. Add new method `_generate_script(commands, env_vars)` that:
   - Creates bash script header with `#!/bin/bash`
   - Adds `set -e` for error handling
   - Exports all environment variables
   - Appends all commands
   - Returns script content as string

2. Add new method `_exec_script(script_file, env)` that:
   - Makes script executable
   - Executes script via subprocess
   - Captures output to log file
   - Returns exit code

3. Modify `exec_cmds()` to:
   - Generate script for all commands
   - Write script to `/tmp/exec_<phase>_<timestamp>_<uuid>.sh`
   - Execute script once
   - Handle errors and cleanup

**Script Format**:
```bash
#!/bin/bash
set -e
set -o pipefail

# Export environment variables
export VAR1="value1"
export VAR2="value2"

# Commands
command1
command2
command3
```

### Phase 2: Handle Command Types

**Current command formats**:
- String: `"terraform init"`
- Dict: `{"action_name": "terraform init"}`

**Script generation**:
- String commands: Add directly
- Dict commands: Add comment with action name, then command
- Preserve command structure and comments

**Example output**:
```bash
#!/bin/bash
set -e

export TF_PATH="/tmp/tofu/bin/tofu"
export METHOD="apply"

# action: terraform_init
terraform init

# action: terraform_validate
terraform validate

terraform plan -out=tfplan
terraform apply tfplan
```

### Phase 3: Error Handling and Logging

**Error Handling**:
- Use `set -e` for automatic exit on error
- Use `set -o pipefail` for pipe errors
- Capture exit code from script execution
- Preserve error messages in results

**Logging**:
- Redirect script output to log file: `/tmp/exec_<phase>_<timestamp>.log`
- Stream output to logger in real-time (optional)
- Upload log file to S3 after execution
- Clean up script and log files after execution

### Phase 4: Environment Variable Handling

**Current**: Environment variables passed to each subprocess call

**New**: 
- Export all environment variables at top of script
- Merge `self.env_vars` with `os.environ`
- Format as `export KEY="value"` in script
- Handle special characters in values (quotes, newlines, etc.)

### Phase 5: Backward Compatibility

**Lambda Context**:
- Keep existing `exec_cmds()` interface
- Internal implementation changes only
- Same return format: `{"status": bool, "exitcode": int, "failed_message": str}`

**CodeBuild Context**:
- No changes needed (already uses buildspec)
- Consider future unification if desired

### Phase 6: Testing Considerations

**Test Cases**:
1. Single command execution
2. Multiple commands execution
3. Command failure handling (should stop on first error)
4. Environment variable propagation
5. Output logging to S3
6. Script cleanup after execution
7. Special characters in commands/environment variables

## Implementation Details

### File Structure

```
deployment/2-lambda-and-codebuild-executors/lambda/iac-ci-executors/iac_ci/exec_log_s3.py
├── _generate_script(commands, env_vars)  # NEW
├── _exec_script(script_file, env)        # NEW
├── exec_cmds(commands)                   # MODIFIED
└── _exec_cmd(command, env)                # KEEP (for backward compat or special cases)
```

### Script Generation Logic

```python
def _generate_script(self, commands, env_vars):
    """Generate bash script from commands and environment variables."""
    lines = [
        "#!/bin/bash",
        "set -e",
        "set -o pipefail",
        ""
    ]
    
    # Export environment variables
    for key, value in env_vars.items():
        # Escape special characters
        escaped_value = value.replace('"', '\\"').replace('$', '\\$')
        lines.append(f'export {key}="{escaped_value}"')
    
    lines.append("")
    
    # Add commands
    for cmd_item in commands:
        if isinstance(cmd_item, str):
            lines.append(cmd_item)
        elif isinstance(cmd_item, dict):
            name, cmd = next(iter(cmd_item.items()))
            lines.append(f"# action: {name}")
            lines.append(cmd)
        lines.append("")
    
    return "\n".join(lines)
```

### Script Execution Logic

```python
def _exec_script(self, script_file, env):
    """Execute bash script and capture output."""
    import uuid
    import time
    
    # Make script executable
    os.chmod(script_file, 0o755)
    
    # Generate log file path
    timestamp = int(time.time())
    unique_id = uuid.uuid4().hex[:8]
    log_file = f"/tmp/exec_{timestamp}_{unique_id}.log"
    
    # Execute script with output redirection
    process = subprocess.Popen(
        ["bash", script_file],
        env=env,
        stdout=open(log_file, 'w'),
        stderr=subprocess.STDOUT,
        universal_newlines=True
    )
    
    exitcode = process.wait()
    
    # Read and log output
    if os.path.exists(log_file):
        with open(log_file, 'r') as f:
            for line in f:
                logger.debug(line.rstrip())
    
    return exitcode, log_file
```

## Migration Strategy

### Step 1: Implement New Methods
- Add `_generate_script()` method
- Add `_exec_script()` method
- Test independently

### Step 2: Update exec_cmds()
- Modify to use script generation
- Keep same interface and return format
- Test with existing command structures

### Step 3: Cleanup
- Remove or deprecate `_exec_cmd()` if no longer needed
- Update documentation
- Add comments explaining new approach

### Step 4: Validation
- Test in Lambda environment
- Verify S3 logging still works
- Check error handling
- Validate environment variable propagation

## Benefits Summary

1. **Performance**: ~90% reduction in subprocess calls
2. **Code Simplification**: ~50% less code in exec_cmds()
3. **Debugging**: Can inspect script before execution
4. **Error Handling**: Native bash error handling
5. **Maintainability**: Easier to understand and modify
6. **Logging**: Unified output stream

## Risks and Mitigation

### Risk 1: Script Injection
- **Mitigation**: Commands already come from trusted source (Python code)
- **Mitigation**: Use proper escaping for environment variables

### Risk 2: Script File Permissions
- **Mitigation**: Set explicit permissions (0o755)
- **Mitigation**: Use secure temp directory (/tmp)

### Risk 3: Large Scripts
- **Mitigation**: Scripts are typically small (<100 commands)
- **Mitigation**: Monitor script size in logs

### Risk 4: Backward Compatibility
- **Mitigation**: Keep same interface
- **Mitigation**: Same return format
- **Mitigation**: Test with existing command structures

## Success Criteria

1. ✅ All existing tests pass
2. ✅ Commands execute in same order
3. ✅ Error handling works correctly
4. ✅ Environment variables propagate correctly
5. ✅ Logging to S3 still works
6. ✅ Performance improvement measurable
7. ✅ Code is simpler and more maintainable

## Future Enhancements

1. **Unified Approach**: Consider using scripts for CodeBuild too
2. **Script Caching**: Cache generated scripts for repeated operations
3. **Parallel Execution**: Support parallel command execution where safe
4. **Script Templates**: Use Jinja2 templates for complex scripts
5. **Dry Run Mode**: Generate script without executing for debugging

## Files to Modify

1. `deployment/2-lambda-and-codebuild-executors/lambda/iac-ci-executors/iac_ci/exec_log_s3.py`
   - Add `_generate_script()` method
   - Add `_exec_script()` method
   - Modify `exec_cmds()` method

## Files to Review (No Changes)

1. `deployment/2-lambda-and-codebuild-executors/lambda/iac-ci-executors/iac_ci/tf.py`
   - Uses `ShellOut.exec_cmds()` - should work with new implementation

2. `src/iac_ci/helper/resource/lambdabuild.py`
   - Generates commands - should work as-is

3. `src/iac_ci/helper/resource/codebuild.py`
   - Uses buildspec - no changes needed

## Testing Plan

1. **Unit Tests**: Test script generation with various command types
2. **Integration Tests**: Test full execution flow in Lambda
3. **Error Tests**: Test error handling and failure scenarios
4. **Performance Tests**: Measure improvement in execution time
5. **Compatibility Tests**: Verify existing functionality still works


