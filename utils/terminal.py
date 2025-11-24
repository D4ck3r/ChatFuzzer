import asyncio
import logging
from rich.console import Console
from rich.table import Table
from rich.live import Live
from rich.logging import RichHandler
from rich.layout import Layout
from rich.panel import Panel
from rich.align import Align
from rich.box import ROUNDED
from datetime import datetime, timedelta
import git
import psutil
from utils import utils
import pickle
import os 
import aiofiles

class RichLoggerDisplay:
    def __init__(self, global_config):
        self.global_config = global_config
        self.start_time = datetime.now()
        self.console = Console()
        self.product = self.global_config[self.global_config["Fuzzer"]["name"]]
        self.seed_num = 0
        self.send_seed_num = 0
        self.unique_template_num = 0
        self.template_num = 0
        self.seed_response_num = 0
        self.temlates_vars = {
            "Seed Templates": 0,
            "Templates Processed": 0,
            "Seeds": 0,
            "Root ST": 0,
            "Leaf ST": 0,
            "Thompson Sampling Round": 0,
            "Fuzz Connection": 0
        }

        self.info_vars = {
            "IoT Product": self.global_config["Fuzzer"]["name"] + self.product["version"],
            "Target": self.product["type"]+"://"+self.product["host"]+":"+self.product["port"],
            "Web Requests": 0,
            "Login Status": "Login",
            "Run Time": 0,
        }

        self.results_vars = {
            "Bug Number": 0,
            "Interesting Seeds": 0,
            "Total Fuzzing Times": 0
        }

        self.gpt_vars = {
            "LLM request packages": 0,
            "LLM Code Analysis": 0
        }

        self.configure_logging()

    def configure_logging(self):
        # 使用 RichHandler 实现彩色和高亮的日志输出
        rich_handler = RichHandler(
            console=self.console,
            show_time=True,
            show_path=False,
            show_level=True,
            rich_tracebacks=True,
            markup=True
        )
        rich_handler.setLevel(logging.INFO)
        file_handler = logging.FileHandler('project.log')  # 将日志记录到文件
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
        
        logging.basicConfig(
            level=logging.INFO,
            format="%(message)s",
            handlers=[file_handler]
        )
        self.logger = logging.getLogger('rich_logger')
        self.logger.info("[bold magenta]Logging initialized[/]")

    async def count_connections(self, port, ip_address):
        count = 0
        connections = psutil.net_connections(kind='inet')
        for conn in connections:
            if (conn.status == 'ESTABLISHED' and 
                conn.raddr.port == int(port) and 
                conn.raddr.ip == ip_address):
                count += 1
        return count
            
    async def copy_new_vul_files_async(self, src_dir, dst_dir="file"):
        # 确保目标目录存在
        os.makedirs(dst_dir, exist_ok=True)

        # src_dir 中现有的文件
        existing_files = set(os.listdir(src_dir))

        # 对当前的文件名做一个快照，避免迭代时容器被修改
        filenames = list(utils.vul_dict)

        for filename in filenames:
            # 源目录里没有这个文件，跳过
            if filename not in existing_files:
                continue

            src_path = os.path.join(src_dir, filename)
            dst_path = os.path.join(dst_dir, filename)

            try:
                # 先读出源文件数据
                async with aiofiles.open(src_path, "rb") as f_src:
                    data = await f_src.read()

                # 先 unpickle 看结构
                obj = pickle.loads(data)

                # 这里假设你的结构是 dict，有 "id" 和 "index" 两个 key
                seed_id = obj["id"]
                seed_index = obj["index"]
                key = (seed_id, seed_index)

            except KeyError as e:
                # 没有 id/index 的就当作无效种子，直接跳过
                print(f"{filename} missing key {e}, skip")
                continue
            except Exception as e:
                print(f"Failed to read/unpickle {src_path}: {e}")
                continue

            # 如果这个 (id, index) 以前见过，就不再复制
            if key in utils.vul_seen_keys:
                continue
            
            self.results_vars["Bug Number"] += 1
            # 走到这里说明是一个新的种子
            try:
                # 把原始文件写到目标目录（直接用刚才读出来的 data）
                async with aiofiles.open(dst_path, "wb") as f_dst:
                    await f_dst.write(data)
            except Exception as e:
                print(f"Failed to copy {src_path} -> {dst_path}: {e}")
                continue

            # 记录：这个 (id, index) 已经处理过
            utils.vul_seen_keys.add(key)
            # 可选：同时记录这个文件名已经复制过
            utils.vul_copied.add(filename)

    async def update_variables(self):
        vuldir = self.global_config["Fuzzer"]["vuldir"]
        os.makedirs(vuldir, exist_ok=True)
        filepath = os.path.join(vuldir, "vul_dict.pkl")
        while True:
            self.temlates_vars["Seeds"] = str(self.send_seed_num)+"/"+str(self.seed_num)+ f" ({self.seed_response_num})"
            self.temlates_vars["Seed Templates"] = str(self.unique_template_num) + "/" + str(self.template_num) 
            self.temlates_vars["Fuzz Connection"] = await utils.connect_count.get_value() #await self.count_connections(self.product["port"], self.product["host"])

            vul = utils.vul_dict
            if vul and vul != utils.last_saved_vul_dict:
                with open(filepath, "wb") as f:
                    pickle.dump(vul, f)
                utils.last_saved_vul_dict = vul.copy()      

            await self.copy_new_vul_files_async(self.global_config["Fuzzer"]["debug_dir_seed"],vuldir)    
            # with open(filepath, "wb") as f:
            #     pickle.dump(utils.vul_dict, f)
            await asyncio.sleep(0.0005)

    def render_introduction_table(self):
        # Create a table with a title and a rounded box, but without shown headers
        table = Table(title="[bold bright_yellow]" + self.global_config["Panel"]["left_top_name"] + "[/]", expand=True, box=ROUNDED, show_header=False, show_lines=False)
        # Define the columns to set their styles but hide the headers
        table.add_column("[bold green]Variable[/]", justify="left", style="cyan", no_wrap=True)
        table.add_column("[bold yellow]Value[/]", justify="left", style="bright_black", no_wrap=True)
        # Add rows from key-value pairs in self.info_vars
        for key, value in self.info_vars.items():
            table.add_row(str(key), str(value))
        
        return table
    
    def render_template_table(self):
        table = Table(title="[bold bright_yellow]"+ self.global_config["Panel"]["left_mid_name"] +"[/]", expand=True, box=ROUNDED, show_header=False, show_lines=False)
        
        # Define the columns to set their styles but hide the headers
        table.add_column("[bold green]Another Variable[/]", justify="left", style="cyan", no_wrap=True)
        table.add_column("[bold yellow]Another Value[/]", justify="left", style="magenta", no_wrap=True)
        
        for key, value in self.temlates_vars.items():
            table.add_row(str(key), str(value))
        
        return table
    
    def render_result_table(self):
        table = Table(title="[bold bright_yellow]"+ self.global_config["Panel"]["right_mid_name"] +"[/]", expand=True, box=ROUNDED, show_header=False, show_lines=False)
        
        # Define the columns to set their styles but hide the headers
        table.add_column("[bold green]Another Variable[/]", justify="left", style="cyan", no_wrap=True)
        table.add_column("[bold yellow]Another Value[/]", justify="left", style="bright_red", no_wrap=True)
        
        for key, value in self.results_vars.items():
            table.add_row(str(key), str(value))
        
        return table
    
    def render_gpt_table(self):
        table = Table(title="[bold bright_yellow]"+ self.global_config["Panel"]["right_top_name"] +"[/]", expand=True, box=ROUNDED, show_header=False, show_lines=False)
        
        # Define the columns to set their styles but hide the headers
        table.add_column("[bold green]Another Variable[/]", justify="left", style="cyan", no_wrap=True)
        table.add_column("[bold yellow]Another Value[/]", justify="left", style="bright_green", no_wrap=True)
        
        for key, value in self.gpt_vars.items():
            table.add_row(str(key), str(value))
        
        return table
    
    def format_runtime(self, elapsed_time):
        days, seconds = elapsed_time.days, elapsed_time.seconds
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        seconds = seconds % 60
        return f"{days} days, {hours} hrs, {minutes} min, {seconds} sec"

    async def update_runtime(self):
        elapsed_time = datetime.now() - self.start_time
        self.info_vars["Run Time"] = self.format_runtime(elapsed_time)
    
    async def display(self):
        layout = self.create_layout()
        # await self.update_variables()
        with Live(layout, refresh_per_second=1, console=self.console) as live:
            while True:
                # 更新 layout 来防止重叠
                # layout = self.create_layout()
                layout["left_top_table"].update(self.render_introduction_table())
                layout["left_mid_table"].update(self.render_template_table())
                layout["right_top_table"].update(self.render_gpt_table())
                layout["right_mid_table"].update(self.render_result_table())
                # live.update(layout)
                await self.update_runtime()
                await asyncio.sleep(0.001)

    def project_info(self, repo_path = '.'):
        repo = git.Repo(repo_path, search_parent_directories=True)
        branch = repo.active_branch.name
        last_commit = repo.head.commit
        date_time = last_commit.authored_datetime
        return f"[bold dark_red]Git branch[/] [bold blue]{branch}@{str(last_commit)}[/] , [bold dark_red]Last Update Time[/] [bold blue]{date_time}[/]"

    def create_layout(self):
        layout = Layout()
        # 顶部布局
        layout.split_column(
            Layout(Panel(Align.center(self.global_config["Panel"]["panel_name"])), name="header", size=3),
            Layout(name="main", ratio=1),
            Layout(Panel(Align.center(self.project_info())), name="footer", size=3),
        )

        # 主布局
        layout["main"].split_row(
            Layout(name="left", ratio=1),
            Layout(name="right"),
        )

        # layout["footer"].split_row(
        #     Layout(name="left", ratio=1),
        #     Layout(name="right"),
        # )
        # 添加表格到左侧布局 
        introduction_table = self.render_introduction_table()
        another_table = self.render_template_table()
        
        gpt_table = self.render_gpt_table()
        result_table = self.render_result_table()
        # 左侧布局的拆分，将两个表格垂直排列
        layout["left"].split_column(
            Layout(introduction_table, ratio=1, name="left_top_table"),
            Layout(another_table, ratio=2, name="left_mid_table"),
        )

        layout["right"].split_column(
            Layout(gpt_table, ratio=1, name="right_top_table"),
            Layout(result_table, ratio=2, name="right_mid_table"),
        )

        return layout
    

    
    async def run(self):
        variable_task = self.update_variables()
        display_task = self.display()
        await asyncio.gather(variable_task, display_task)

if __name__ == "__main__":
    display = RichLoggerDisplay()
    asyncio.run(display.run())