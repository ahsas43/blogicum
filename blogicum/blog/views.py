from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, QuerySet
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.generic import ListView

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post


User = get_user_model()
POSTS_PER_PAGE = 10


def published_posts(queryset: QuerySet | None = None) -> QuerySet:
    if queryset is None:
        queryset = Post.objects.all()
    return (
        queryset.filter(
            is_published=True,
            pub_date__lte=timezone.now(),
            category__is_published=True,
        )
        .select_related('author', 'location', 'category')
        .annotate(comment_count=Count('comments'))
        .order_by('-pub_date')
    )


class PostListView(ListView):
    model = Post
    template_name = 'blog/index.html'
    context_object_name = 'post_list'
    paginate_by = POSTS_PER_PAGE

    def get_queryset(self):
        return published_posts()


def post_detail(request: HttpRequest, post_id: int) -> HttpResponse:
    queryset = (
        Post.objects.select_related('author', 'location', 'category')
        .annotate(comment_count=Count('comments'))
    )
    published_filter = Q(
        is_published=True,
        pub_date__lte=timezone.now(),
        category__is_published=True,
    )
    if request.user.is_authenticated:
        queryset = queryset.filter(published_filter | Q(author=request.user))
    else:
        queryset = queryset.filter(published_filter)
    post = get_object_or_404(queryset, pk=post_id)
    comments = post.comments.select_related('author').order_by('created_at')
    form = CommentForm() if request.user.is_authenticated else None
    return render(
        request,
        'blog/detail.html',
        {'post': post, 'comments': comments, 'form': form},
    )


def category_posts(request: HttpRequest, category_slug: str) -> HttpResponse:
    category = get_object_or_404(
        Category,
        slug=category_slug,
        is_published=True,
    )
    post_list = published_posts(category.posts.all())
    paginator = Paginator(post_list, POSTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'blog/category.html',
        {'category': category, 'page_obj': page_obj, 'post_list': page_obj},
    )


def profile(request: HttpRequest, username: str) -> HttpResponse:
    profile_user = get_object_or_404(User, username=username)
    posts = Post.objects.filter(author=profile_user)
    if not (
        request.user.is_authenticated and request.user == profile_user
    ):
        posts = posts.filter(
            is_published=True,
            pub_date__lte=timezone.now(),
            category__is_published=True,
        )
    posts = (
        posts.select_related('author', 'location', 'category')
        .annotate(comment_count=Count('comments'))
        .order_by('-pub_date')
    )
    paginator = Paginator(posts, POSTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'blog/profile.html',
        {
            'profile': profile_user,
            'page_obj': page_obj,
            'post_list': page_obj,
        },
    )


@login_required
def edit_profile(request: HttpRequest) -> HttpResponse:
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect(
                'blog:profile', username=request.user.username
            )
    else:
        form = ProfileForm(instance=request.user)
    return render(request, 'blog/user.html', {'form': form})


@login_required
def post_create(request: HttpRequest) -> HttpResponse:
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            return redirect('blog:profile', username=request.user.username)
    else:
        form = PostForm()
    return render(request, 'blog/create.html', {'form': form})


@login_required
def post_edit(request: HttpRequest, post_id: int) -> HttpResponse:
    post = get_object_or_404(Post, pk=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', post_id=post.pk)
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            form.save()
            return redirect('blog:post_detail', post_id=post.pk)
    else:
        form = PostForm(instance=post)
    return render(
        request,
        'blog/create.html',
        {'form': form, 'post': post},
    )


@login_required
def post_delete(request: HttpRequest, post_id: int) -> HttpResponse:
    post = get_object_or_404(Post, pk=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', post_id=post.pk)
    if request.method == 'POST':
        author_username = post.author.username
        post.delete()
        return redirect('blog:profile', username=author_username)
    return render(
        request,
        'blog/create.html',
        {'post': post, 'form': PostForm(instance=post)},
    )


@login_required
def add_comment(request: HttpRequest, post_id: int) -> HttpResponse:
    post = get_object_or_404(Post, pk=post_id)
    if request.method == 'POST':
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.author = request.user
            comment.post = post
            comment.save()
            return redirect('blog:post_detail', post_id=post.pk)
        comments = post.comments.select_related('author').order_by(
            'created_at'
        )
        return render(
            request,
            'blog/detail.html',
            {'post': post, 'comments': comments, 'form': form},
        )
    return redirect('blog:post_detail', post_id=post.pk)


@login_required
def edit_comment(
    request: HttpRequest, post_id: int, comment_id: int
) -> HttpResponse:
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        form = CommentForm(request.POST, instance=comment)
        if form.is_valid():
            form.save()
            return redirect('blog:post_detail', post_id=post_id)
    else:
        form = CommentForm(instance=comment)
    return render(
        request,
        'blog/comment.html',
        {'form': form, 'comment': comment},
    )


@login_required
def delete_comment(
    request: HttpRequest, post_id: int, comment_id: int
) -> HttpResponse:
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})
