import os
import sys
import unittest
from ai.memory import store


@unittest.skipUnless(os.getenv("ZENTRIX_TEST_DB"),"requires local PostgreSQL and Redis")
class Stdio(unittest.IsolatedAsyncioTestCase):
    async def test_read_only(self):
        from mcp import ClientSession,StdioServerParameters
        from mcp.client.stdio import stdio_client
        store.install()
        token=store.issue(scope="read")
        owner=store.auth(token)[0]
        params=StdioServerParameters(command=sys.executable,args=["-m","ai.mcp.server"],
                                     env={"ZENTRIX_KEY":token})
        try:
            async with stdio_client(params) as (r,w):
                async with ClientSession(r,w) as client:
                    await client.initialize()
                    names={x.name for x in (await client.list_tools()).tools}
                    self.assertIn("get_atm_strike",names)
                    self.assertNotIn("run_backtest",names)
                    response=await client.call_tool("get_atm_strike",{"day":"2024-01-04","minute":"09:30"})
                    self.assertFalse(response.isError,response.content)
                    self.assertGreater(response.structuredContent["result"],0)
                    self.assertTrue((await client.call_tool("run_backtest",{})).isError)
        finally:
            with store.db() as c:
                c.execute("DELETE FROM z_keys WHERE owner_id=%s",(owner,))
                c.execute("DELETE FROM z_audit WHERE owner_id=%s",(owner,))
