from aiohttp import web
import json
import logging
import time

from utils import utils


class ResultHTTPServer:
    def __init__(self, host="0.0.0.0", port=8081, monitor=None):
        self.host = host
        self.port = port
        self.monitor = monitor

        self.app = web.Application()
        self.app.add_routes([
            web.post("/api/result-count", self.handle_result_count),
            web.get("/", self.handle_result_status),  # ✅ 新增 GET 路由
        ])

        self.runner = None
        self.site = None

    # ========= POST 接口：客户端上报 ==========
    async def handle_result_count(self, request: web.Request):
        try:
            data = await request.json()
        except json.JSONDecodeError:
            return web.json_response({"error": "invalid json"}, status=400)

        node_id = data.get("node_id")
        result_dir = data.get("result_dir")
        file_count = data.get("file_count")
        timestamp = data.get("timestamp")

        if node_id is None or file_count is None:
            return web.json_response({"error": "node_id and file_count required"}, status=400)

        logging.info(
            f"[ResultCount] node={node_id}, dir={result_dir}, "
            f"count={file_count}, ts={timestamp}"
        )

        return web.json_response({"status": "ok"})

    # ========= GET 接口：查询结果 ==========
    async def handle_result_status(self, request: web.Request):
        """
        示例调用: /api/result-status?id=worker-01
        """
        node_id = request.rel_url.query.get("id")  # 从 URL 获取参数
        logging.info("xxxxxxxxxx")
        now = time.time()
        if node_id not in utils.vul_dict:
            # utils.display.results_vars["Bug Number"] += 1
            utils.vul_dict[node_id] = {
                "count": 1,
                "first_seen": now,
                "last_seen": now,
                "times_seen": 1
            }
            compare = "first_time_seen"
        else:
            # === 已经存在，更新结构 ===
            info = utils.vul_dict[node_id]
            info["times_seen"] += 1
            info["last_seen"] = now
            compare = "already_exists"
        if not node_id:
            return web.json_response({"error": "node_id required"}, status=400)

        # # 假设 monitor 有存储数据的功能
        # if self.monitor:
        #     data = self.monitor.get_result_status(node_id)  # 例如 { "file_count": 10, "timestamp": ... }
        # else:
        #     data = None

        # if not data:
        #     return web.json_response({"error": "node not found"}, status=404)

        return web.json_response({
            "id": node_id,
            # "status": data
        })

    # ========= 启动 HTTP 服务 ==========
    async def start(self):
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, self.host, self.port)
        await self.site.start()

        logging.info(f"[HTTP] Result server started on {self.host}:{self.port}")

    # ========= 停止 HTTP 服务 ==========
    async def stop(self):
        if self.runner:
            await self.runner.cleanup()
            logging.info("[HTTP] Result server stopped")
