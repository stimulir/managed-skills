#!/usr/bin/env python3
"""Offline practical-content signals from a normalized library and optional thresholds."""
import argparse,json
from pathlib import Path
from library import validate_post,practical_signals,atomic
p=argparse.ArgumentParser(description=__doc__);p.add_argument('library');p.add_argument('--policy');p.add_argument('--output',required=True);a=p.parse_args()
data=json.loads(Path(a.library).read_text());policy=json.loads(Path(a.policy).read_text()) if a.policy else {}
atomic(a.output,{'schema_version':1,'policy':policy,'references':[{'id':post['id'],'url':post['url'],'signals':practical_signals(post,policy)} for post in map(validate_post,data['posts'])]})
