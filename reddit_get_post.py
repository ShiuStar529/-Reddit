import praw
import mysql.connector
import time
from mysql.connector import Error
from praw.exceptions import RedditAPIException

# --- 配置区域 ---
# 将所有配置信息集中在此处，便于修改

# 1. Reddit API 凭证
REDDIT_CONFIG = {
    "client_id": "nwfoEhqKMeLoKdTPEzHoyQ",
    "client_secret": "tx8T-92IpmeMdrVyikn4FBIuiHGmgA",
    "username": "Zestyclose-Yak-2393",
    "password": "Zyx123456..",
    "user_agent": "windows:my-comment-bot:v2.0 (by /u/Zestyclose-Yak-2393)"
}

# 2. MySQL 数据库配置
DB_CONFIG = {
    'host': '8.153.166.255',
    'port': 3306,
    'user': 'zyx',
    'password': '114514',
    'database': 'reddit_auto_system'
}


class RedditFetcher:
    """专门负责与 Reddit API 交互的类。"""

    def __init__(self, reddit_config):
        """
        初始化 RedditFetcher。
        :param reddit_config: 包含 Reddit API 凭证的字典。
        """
        self.reddit_config = reddit_config
        self.reddit = None

    def connect(self):
        """连接到 Reddit API。"""
        try:
            self.reddit = praw.Reddit(
                client_id=self.reddit_config['client_id'],
                client_secret=self.reddit_config['client_secret'],
                user_agent=self.reddit_config['user_agent'],
                username=self.reddit_config['username'],
                password=self.reddit_config['password'],
            )
            print(f"成功以 u/{self.reddit.user.me()} 的身份登录 Reddit！")
        except RedditAPIException as e:
            print(f"发生 Reddit API 错误: {e}")
            raise

    def fetch_hot_posts(self, subreddit_name, limit=10):
        """
        从指定的 subreddit 获取热门帖子。
        :param subreddit_name: Subreddit 名称。
        :param limit: 获取的帖子数量。
        :return: 一个 PRAW submission 对象生成器。
        """
        if not self.reddit:
            print("错误：未连接到 Reddit。请先调用 connect() 方法。")
            return

        subreddit = self.reddit.subreddit(subreddit_name)
        print(f"\n--- 正在从 r/{subreddit.display_name} 获取 {limit} 个热门帖子 ---")
        return subreddit.hot(limit=limit)


class DatabaseManager:
    """专门负责与 MySQL 数据库交互的类。"""

    def __init__(self, db_config):
        """
        初始化 DatabaseManager。
        :param db_config: 包含数据库连接信息的字典。
        """
        self.db_config = db_config
        self.db_conn = None
        self.db_cursor = None
        self.COLUMN_ORDER = [
            "subreddit_picked_time", "subreddit_created_time", "subreddit",
            "subreddit_description", "subreddit_subscribers", "submission_created_time",
            "submission_id", "submission_title", "submission_text", "submission_media",
            "submission_num_comments", "submission_num_likes", "submission_num_views",
            "submission_num_duplicates", "submission_num_reports"
        ]

    def connect(self):
        """连接到 MySQL 数据库。"""
        try:
            print("正在连接到 MySQL 数据库...")
            self.db_conn = mysql.connector.connect(**self.db_config)
            self.db_cursor = self.db_conn.cursor()
            print("成功连接到 MySQL 数据库！")
        except Error as e:
            print(f"发生 MySQL 连接错误: {e}")
            raise

    def setup_table(self):
        """检查并创建数据库表。"""
        print("正在检查并创建 'post_2' 表...")
        create_table_query = '''
        CREATE TABLE IF NOT EXISTS post_2 (
            subreddit_picked_time BIGINT,
            subreddit_created_time BIGINT,
            subreddit VARCHAR(255) NOT NULL,
            subreddit_description TEXT,
            subreddit_subscribers INT,
            submission_created_time BIGINT,
            submission_id VARCHAR(255) PRIMARY KEY,
            submission_title TEXT,
            submission_text LONGTEXT,
            submission_media TEXT,
            submission_num_comments INT,
            submission_num_likes INT,
            submission_num_views INT,
            submission_num_duplicates INT,
            submission_num_reports INT
        )
        '''
        self.db_cursor.execute(create_table_query)
        print("'post_2' 表已准备就绪。")

    def save_post(self, post_dict):
        """将帖子字典数据插入或更新到数据库。"""
        insert_query = """
        INSERT INTO post_2 (
            subreddit_picked_time, subreddit_created_time, subreddit, subreddit_description, 
            subreddit_subscribers, submission_created_time, submission_id, submission_title, 
            submission_text, submission_media, submission_num_comments, submission_num_likes, 
            submission_num_views, submission_num_duplicates, submission_num_reports
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE 
            submission_title=VALUES(submission_title), 
            submission_num_likes=VALUES(submission_num_likes),
            subreddit_picked_time=VALUES(subreddit_picked_time);
        """
        post_data_tuple = tuple(post_dict[key] for key in self.COLUMN_ORDER)
        self.db_cursor.execute(insert_query, post_data_tuple)
        print(f" -> 帖子 '{post_dict['submission_id']}' 的数据已成功插入或更新到数据库。")

    def commit(self):
        """提交数据库事务。"""
        self.db_conn.commit()

    def rollback(self):
        """回滚数据库事务。"""
        self.db_conn.rollback()

    def close(self):
        """关闭数据库连接。"""
        if self.db_cursor:
            self.db_cursor.close()
        if self.db_conn and self.db_conn.is_connected():
            self.db_conn.close()
            print("\nMySQL 连接已关闭。")


class RedditArchiver:
    """
    协调 RedditFetcher 和 DatabaseManager 来完成存档任务的总指挥。
    """

    def __init__(self, reddit_config, db_config):
        self.fetcher = RedditFetcher(reddit_config)
        self.db_manager = DatabaseManager(db_config)

    def _transform_submission_to_dict(self, submission):
        """将 PRAW submission 对象转换为标准字典。"""
        return {
            "subreddit_picked_time": int(time.time()),
            "subreddit_created_time": int(submission.subreddit.created_utc),
            "subreddit": submission.subreddit.display_name,
            "subreddit_description": submission.subreddit.public_description,
            "subreddit_subscribers": submission.subreddit.subscribers,
            "submission_created_time": int(submission.created_utc),
            "submission_id": submission.id,
            "submission_title": submission.title,
            "submission_text": submission.selftext,
            "submission_media": str(submission.media) if submission.media else None,
            "submission_num_comments": submission.num_comments,
            "submission_num_likes": submission.ups,
            "submission_num_views": getattr(submission, 'view_count', 0),
            "submission_num_duplicates": 0,  # PRAW submission对象通常没有此属性, 默认为0
            "submission_num_reports": submission.num_reports if submission.num_reports is not None else 0
        }

    def run(self, subreddit_name, limit=10):
        """运行整个存档流程。"""
        self.fetcher.connect()
        self.db_manager.connect()
        self.db_manager.setup_table()

        posts_generator = self.fetcher.fetch_hot_posts(subreddit_name, limit)
        if not posts_generator:
            return

        for submission in posts_generator:
            print(f"\n正在处理帖子 ID: {submission.id}, 标题: {submission.title}")
            try:
                post_dict = self._transform_submission_to_dict(submission)
                self.db_manager.save_post(post_dict)
                self.db_manager.commit()
                print(" -> 数据库事务已提交。")

                print(" -> 操作完成，暂停30秒...")
                time.sleep(30)

            except Error as db_err:
                print(f" !! 处理帖子 {submission.id} 时发生数据库错误: {db_err}")
                self.db_manager.rollback()
            except Exception as e:
                print(f" !! 处理帖子 {submission.id} 时发生未知错误: {e}")

    def close(self):
        """关闭所有连接。"""
        self.db_manager.close()


def main():
    """程序主入口。"""
    archiver = RedditArchiver(REDDIT_CONFIG, DB_CONFIG)
    try:
        archiver.run(subreddit_name="contact", limit=3)
    except Exception as e:
        print(f"\n发生严重错误，程序终止: {e}")
    finally:
        archiver.close()


if __name__ == "__main__":
    main()

