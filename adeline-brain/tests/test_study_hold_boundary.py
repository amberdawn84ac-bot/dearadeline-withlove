"""Check the actual edited handler's early hold guard without loading app services."""
import ast
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from app.curriculum.teaching_hold import require_teaching_open

ROOT=Path(__file__).resolve().parents[1]


class StudyHoldTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_copy_or_invite_when_held(self):
        source=(ROOT/'app/api/study.py').read_text()
        node=next(n for n in ast.parse(source).body if isinstance(n,ast.AsyncFunctionDef) and n.name=='update')
        node.decorator_list=[]
        # Extract actual guard, then deliberately stop at the first downstream event.
        guard=node.body[0]
        self.assertIsInstance(guard,ast.If)
        node.body=[guard,ast.Raise(exc=ast.Call(func=ast.Name(id="ReachedDownstream",ctx=ast.Load()),args=[],keywords=[]))]
        class ReachedDownstream(Exception):
            pass
        env={"Action":object,"Depends":lambda x:None,"get_current_user_id":lambda:None,
            "require_teaching_open":require_teaching_open,"ReachedDownstream":ReachedDownstream}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),"<study-hold>","exec"),env)
        from fastapi import HTTPException
        with patch.dict(os.environ,{"CURRICULUM_TEACHING_HOLD":"true"}):
            for action in ("start","join","approve","invite"):
                with self.assertRaises(HTTPException) as err:
                    await env["update"](SimpleNamespace(action=action),"synthetic")
                self.assertEqual(err.exception.status_code,423)
            for action in ("leave","publish","discard"):
                with self.assertRaises(ReachedDownstream):
                    await env["update"](SimpleNamespace(action=action),"synthetic")

if __name__=="__main__":
    unittest.main()
