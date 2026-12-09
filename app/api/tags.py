import re
import sqlalchemy as sa
from flask import request, abort
from app import db
from app.models import Post, Tag
from app.api import bp
from app.api.auth import token_auth

NAME_RE = re.compile(r'\w{1,64}')


@bp.route('/tags/<name>/posts', methods=['GET'])
@token_auth.login_required
def get_tag_posts(name):
    name = name.lower()
    if not NAME_RE.fullmatch(name):
        abort(404)
    tag = db.session.scalar(sa.select(Tag).where(Tag.name == name))
    if tag is None:
        abort(404)
    page = request.args.get('page', 1, type=int)
    per_page = min(request.args.get('per_page', 10, type=int), 100)
    query = (sa.select(Post).where(Post.tags.any(Tag.id == tag.id))
             .order_by(Post.timestamp.desc(), Post.id.desc()))
    return Post.to_collection_dict(query, page, per_page,
                                   'api.get_tag_posts', name=name)
