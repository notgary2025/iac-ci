"""Engine init-job invocation contract."""
import json
import boto3
from src.core.errors import EngineAckError

def invoke_init_job(function_name: str, payload: dict) -> dict:
    response = boto3.client("lambda").invoke(FunctionName=function_name, InvocationType="RequestResponse", Payload=json.dumps(payload).encode())
    raw = response["Payload"].read()
    try: ack = json.loads(raw)
    except (TypeError, ValueError) as error: raise EngineAckError("malformed engine acknowledgement") from error
    if not isinstance(ack, dict) or ack.get("status") != "ok" or not ack.get("trigger_id"):
        raise EngineAckError("engine acknowledgement missing status or trigger_id")
    if ack["trigger_id"] != payload.get("trigger_id"): raise EngineAckError("engine acknowledgement trigger_id mismatch")
    return ack
