#!/usr/bin/env python3
import argparse
import os
import re
import sys
import shutil
import hashlib
from datetime import datetime, timedelta
from collections import Counter
from pathlib import Path


DEFAULT_NOTES_DIR = os.path.expanduser("~/notes")
TRASH_DIR = os.path.expanduser("~/.notes_trash")


def slugify(title):
    title = title.lower().strip()
    cleaned = re.sub(r'[^\w\s\u4e00-\u9fff-]', '', title)
    cleaned = re.sub(r'[\s_-]+', '-', cleaned).strip('-')
    ascii_part = re.sub(r'[^\x00-\x7f]', '', cleaned)
    if len(ascii_part.strip('-')) == 0:
        md5_hash = hashlib.md5(title.encode('utf-8')).hexdigest()[:8]
        return md5_hash
    return cleaned


def parse_front_matter(content):
    if not content.startswith('---\n'):
        return {}, content
    parts = content.split('---\n', 2)
    if len(parts) < 3:
        return {}, content
    fm_text = parts[1]
    body = parts[2]
    fm = {}
    lines = fm_text.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1
            continue
        match = re.match(r'^(\w+):\s*(.*)$', line)
        if match:
            key, value = match.group(1), match.group(2).strip()
            if value.startswith('[') and value.endswith(']'):
                items = value[1:-1].split(',')
                fm[key] = [item.strip().strip('"\'') for item in items if item.strip()]
            elif value == '':
                items = []
                j = i + 1
                while j < len(lines):
                    next_line = lines[j].rstrip()
                    if not next_line:
                        j += 1
                        continue
                    if next_line.startswith(' ') or next_line.startswith('\t'):
                        stripped = next_line.strip()
                        if stripped.startswith('- '):
                            tag = stripped[2:].strip().strip('"\'')
                            if tag:
                                items.append(tag)
                            j += 1
                        else:
                            break
                    else:
                        break
                fm[key] = items
                i = j - 1
            else:
                fm[key] = value.strip('"\'')
        i += 1
    return fm, body


def build_front_matter(fm):
    lines = ['---']
    for key, value in fm.items():
        if isinstance(value, list):
            lines.append(f'{key}:')
            for item in value:
                lines.append(f'  - {item}')
        else:
            lines.append(f'{key}: {value}')
    lines.append('---')
    return '\n'.join(lines) + '\n'


def get_notes_dir(args):
    return os.path.abspath(os.path.expanduser(args.notes_dir))


def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)


def get_notes(notes_dir):
    notes = []
    if not os.path.exists(notes_dir):
        return notes
    for filename in os.listdir(notes_dir):
        if not filename.endswith('.md'):
            continue
        filepath = os.path.join(notes_dir, filename)
        if not os.path.isfile(filepath):
            continue
        try:
            stat = os.stat(filepath)
            created = datetime.fromtimestamp(stat.st_birthtime) if sys.platform == 'darwin' else datetime.fromtimestamp(stat.st_ctime)
            modified = datetime.fromtimestamp(stat.st_mtime)
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            fm, body = parse_front_matter(content)
            title = fm.get('title', filename[:-3])
            tags = fm.get('tags', [])
            match = re.match(r'^(\d{4}-\d{2}-\d{2})-(.+)$', filename[:-3])
            nid = match.group(2) if match else filename[:-3]
            notes.append({
                'id': nid,
                'filename': filename,
                'filepath': filepath,
                'title': title,
                'tags': tags,
                'created': created,
                'modified': modified,
                'body': body,
                'content': content,
            })
        except OSError:
            print(f'警告: 无法读取文件 {filename}，已跳过', file=sys.stderr)
            continue
    return notes


def md_to_text(md_content):
    fm, body = parse_front_matter(md_content)
    text = body
    text = re.sub(r'^#+\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'`{3,}.*?\n', '', text, flags=re.DOTALL)
    text = re.sub(r'`(.+?)`', r'\1', text)
    text = re.sub(r'!\[.*?\]\(.*?\)', '', text)
    text = re.sub(r'\[(.+?)\]\(.*?\)', r'\1', text)
    text = re.sub(r'^>\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'^[-*+]\s+', '• ', text, flags=re.MULTILINE)
    text = re.sub(r'^\d+\.\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'---+', '─' * 40, text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def cmd_new(args):
    notes_dir = get_notes_dir(args)
    ensure_dir(notes_dir)
    title = args.title
    today = datetime.now().strftime('%Y-%m-%d')
    slug = slugify(title)
    filename = f'{today}-{slug}.md'
    filepath = os.path.join(notes_dir, filename)
    counter = 1
    while os.path.exists(filepath):
        filename = f'{today}-{slug}-{counter}.md'
        filepath = os.path.join(notes_dir, filename)
        counter += 1
    fm = {
        'title': title,
        'date': today,
        'tags': [],
    }
    content = build_front_matter(fm) + '\n'
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f'新建笔记: {filename}')
    print(f'路径: {filepath}')


def cmd_list(args):
    notes_dir = get_notes_dir(args)
    notes = get_notes(notes_dir)
    if args.tag:
        notes = [n for n in notes if args.tag.lower() in [t.lower() for t in n['tags']]]
    if args.sort == 'time':
        notes.sort(key=lambda n: n['created'], reverse=True)
    elif args.sort == 'title':
        notes.sort(key=lambda n: n['title'].lower())
    if not notes:
        print('没有找到笔记')
        return
    for n in notes:
        date_str = n['created'].strftime('%Y-%m-%d')
        tags_str = ' '.join(f'[{t}]' for t in n['tags']) if n['tags'] else ''
        line = f'{date_str}  {n["title"]}'
        if tags_str:
            line += f'  {tags_str}'
        print(line)


def cmd_search(args):
    notes_dir = get_notes_dir(args)
    notes = get_notes(notes_dir)
    keyword = args.keyword.lower()
    results = []
    for n in notes:
        if keyword in n['content'].lower():
            lines = n['content'].split('\n')
            snippet = ''
            for i, line in enumerate(lines):
                if keyword in line.lower():
                    snippet = line.strip()
                    if len(snippet) > 80:
                        idx = snippet.lower().find(keyword)
                        start = max(0, idx - 30)
                        snippet = snippet[start:start + 80]
                        if start > 0:
                            snippet = '...' + snippet
                        if start + 80 < len(line):
                            snippet = snippet + '...'
                    break
            results.append((n, snippet))
    if not results:
        print(f'没有找到包含 "{args.keyword}" 的笔记')
        return
    print(f'找到 {len(results)} 条结果:\n')
    for n, snippet in results:
        date_str = n['created'].strftime('%Y-%m-%d')
        print(f'{date_str}  {n["title"]}')
        if snippet:
            print(f'  {snippet}')
        print()


def cmd_view(args):
    notes_dir = get_notes_dir(args)
    notes = get_notes(notes_dir)
    query = args.query.lower()
    target = None
    for n in notes:
        if query == n['id'].lower() or query == n['title'].lower() or query == n['filename'][:-3].lower():
            target = n
            break
    if not target:
        print(f'未找到笔记: {args.query}')
        return
    print('=' * 60)
    print(f'标题: {target["title"]}')
    print(f'日期: {target["created"].strftime("%Y-%m-%d %H:%M")}')
    if target['tags']:
        print(f'标签: {", ".join(target["tags"])}')
    print('=' * 60)
    print()
    print(md_to_text(target['content']))
    print()


def cmd_delete(args):
    notes_dir = get_notes_dir(args)
    notes = get_notes(notes_dir)
    query = args.query.lower()
    target = None
    for n in notes:
        if query == n['id'].lower() or query == n['title'].lower() or query == n['filename'][:-3].lower():
            target = n
            break
    if not target:
        print(f'未找到笔记: {args.query}')
        return
    confirm = input(f'确定要删除笔记 "{target["title"]}" 吗? (y/N): ').strip().lower()
    if confirm != 'y':
        print('已取消')
        return
    ensure_dir(TRASH_DIR)
    trash_path = os.path.join(TRASH_DIR, target['filename'])
    counter = 1
    base, ext = os.path.splitext(target['filename'])
    while os.path.exists(trash_path):
        trash_path = os.path.join(TRASH_DIR, f'{base}-{counter}{ext}')
        counter += 1
    shutil.move(target['filepath'], trash_path)
    print(f'已移到回收站: {trash_path}')


def cmd_stats(args):
    notes_dir = get_notes_dir(args)
    notes = get_notes(notes_dir)
    total = len(notes)
    all_tags = []
    for n in notes:
        all_tags.extend(n['tags'])
    tag_counts = Counter(all_tags)
    seven_days_ago = datetime.now() - timedelta(days=7)
    recent = sum(1 for n in notes if n['created'] >= seven_days_ago)
    print('=' * 40)
    print(f'笔记总数: {total}')
    print(f'最近7天新建: {recent}')
    print('=' * 40)
    if tag_counts:
        print('\n标签分布:')
        for tag, count in tag_counts.most_common():
            print(f'  {tag}: {count}')
    else:
        print('\n暂无标签')


def main():
    parser = argparse.ArgumentParser(description='Markdown 笔记管理工具')
    parser.add_argument('--notes-dir', default=DEFAULT_NOTES_DIR, help='笔记目录 (默认: ~/notes)')
    subparsers = parser.add_subparsers(dest='command', required=True)
    p_new = subparsers.add_parser('new', help='新建笔记')
    p_new.add_argument('title', help='笔记标题')
    p_list = subparsers.add_parser('list', help='列出笔记')
    p_list.add_argument('--tag', help='按标签过滤')
    p_list.add_argument('--sort', choices=['time', 'title'], default='time', help='排序方式 (默认: time)')
    p_search = subparsers.add_parser('search', help='搜索笔记')
    p_search.add_argument('keyword', help='搜索关键词')
    p_view = subparsers.add_parser('view', help='查看笔记')
    p_view.add_argument('query', help='笔记标题、ID或文件名')
    p_delete = subparsers.add_parser('delete', help='删除笔记')
    p_delete.add_argument('query', help='笔记标题、ID或文件名')
    subparsers.add_parser('stats', help='统计信息')
    args = parser.parse_args()
    if args.command == 'new':
        cmd_new(args)
    elif args.command == 'list':
        cmd_list(args)
    elif args.command == 'search':
        cmd_search(args)
    elif args.command == 'view':
        cmd_view(args)
    elif args.command == 'delete':
        cmd_delete(args)
    elif args.command == 'stats':
        cmd_stats(args)


if __name__ == '__main__':
    main()
