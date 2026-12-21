
import datetime
import hashlib
import os
import time

import requests
from dateutil import relativedelta
from lxml import etree


# GitHub GraphQL API configuration
GITHUB_API = "https://api.github.com/graphql"
REQUEST_TIMEOUT = 60

ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN")
USER_NAME = os.environ.get("USER_NAME")

if not ACCESS_TOKEN:
    raise EnvironmentError("Missing ACCESS_TOKEN environment variable.")

if not USER_NAME:
    raise EnvironmentError("Missing USER_NAME environment variable.")

HEADERS = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "Content-Type": "application/json",
}

QUERY_COUNT = {
    "user_getter": 0,
    "follower_getter": 0,
    "graph_repos_stars": 0,
    "recursive_loc": 0,
    "graph_commits": 0,
    "loc_query": 0,
}

OWNER_ID = None


def daily_readme(birthday):
    """
    Returns the length of time since the GitHub account was created.
    """
    diff = relativedelta.relativedelta(
        datetime.datetime.today(),
        birthday
    )

    return '{} {}, {} {}, {} {}{}'.format(
        diff.years,
        'year' + format_plural(diff.years),
        diff.months,
        'month' + format_plural(diff.months),
        diff.days,
        'day' + format_plural(diff.days),
        ' 🎂' if diff.months == 0 and diff.days == 0 else ''
    )


def format_plural(unit):
    return 's' if unit != 1 else ''


def query_count(funct_id):
    global QUERY_COUNT
    QUERY_COUNT[funct_id] += 1


def simple_request(func_name, query, variables):
    """
    Sends a GraphQL request and validates both HTTP and GraphQL errors.
    """
    try:
        request = requests.post(
            GITHUB_API,
            json={
                'query': query,
                'variables': variables
            },
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as error:
        raise Exception(
            f"{func_name} failed during the HTTP request: {error}"
        ) from error

    if request.status_code != 200:
        raise Exception(
            f"{func_name} failed with HTTP {request.status_code}: "
            f"{request.text[:2000]}"
        )

    try:
        response_data = request.json()
    except ValueError as error:
        raise Exception(
            f"{func_name} returned invalid JSON."
        ) from error

    if response_data.get('errors'):
        raise Exception(
            f"{func_name} returned GraphQL errors: "
            f"{response_data['errors']}"
        )

    if response_data.get('data') is None:
        raise Exception(
            f"{func_name} returned no GraphQL data."
        )

    return response_data


def graph_commits(start_date, end_date):
    """
    Returns the total contribution count between two dates.
    """
    query_count('graph_commits')

    query = '''
    query($start_date: DateTime!, $end_date: DateTime!, $login: String!) {
        user(login: $login) {
            contributionsCollection(from: $start_date, to: $end_date) {
                contributionCalendar {
                    totalContributions
                }
            }
        }
    }'''

    variables = {
        'start_date': start_date,
        'end_date': end_date,
        'login': USER_NAME
    }

    response = simple_request(
        graph_commits.__name__,
        query,
        variables
    )

    user = (response.get('data') or {}).get('user') or {}
    collection = user.get('contributionsCollection') or {}
    calendar = collection.get('contributionCalendar') or {}

    return int(calendar.get('totalContributions') or 0)


def graph_repos_stars(
    count_type,
    owner_affiliation,
    cursor=None,
    add_loc=0,
    del_loc=0
):
    """
    Returns the total number of repositories or stars.

    Repository count uses totalCount.
    Stars are accumulated across all pages.
    """
    query_count('graph_repos_stars')

    query = '''
    query ($owner_affiliation: [RepositoryAffiliation], $login: String!, $cursor: String) {
        user(login: $login) {
            repositories(first: 100, after: $cursor, ownerAffiliations: $owner_affiliation) {
                totalCount
                edges {
                    node {
                        ... on Repository {
                            nameWithOwner
                            stargazers {
                                totalCount
                            }
                        }
                    }
                }
                pageInfo {
                    endCursor
                    hasNextPage
                }
            }
        }
    }'''

    variables = {
        'owner_affiliation': owner_affiliation,
        'login': USER_NAME,
        'cursor': cursor
    }

    response = simple_request(
        graph_repos_stars.__name__,
        query,
        variables
    )

    user = (response.get('data') or {}).get('user') or {}
    repositories = user.get('repositories') or {}

    if count_type == 'repos':
        return int(repositories.get('totalCount') or 0)

    if count_type == 'stars':
        total_stars = stars_counter(repositories.get('edges') or [])
        page_info = repositories.get('pageInfo') or {}

        while page_info.get('hasNextPage'):
            next_cursor = page_info.get('endCursor')

            if not next_cursor:
                break

            next_result = graph_repos_stars_page(
                owner_affiliation,
                next_cursor
            )

            total_stars += stars_counter(
                next_result.get('edges') or []
            )

            page_info = next_result.get('pageInfo') or {}

        return total_stars

    raise ValueError(f"Unknown count_type: {count_type}")


def graph_repos_stars_page(owner_affiliation, cursor):
    """
    Fetches the next page of repository stars.
    """
    query_count('graph_repos_stars')

    query = '''
    query ($owner_affiliation: [RepositoryAffiliation], $login: String!, $cursor: String) {
        user(login: $login) {
            repositories(first: 100, after: $cursor, ownerAffiliations: $owner_affiliation) {
                edges {
                    node {
                        ... on Repository {
                            nameWithOwner
                            stargazers {
                                totalCount
                            }
                        }
                    }
                }
                pageInfo {
                    endCursor
                    hasNextPage
                }
            }
        }
    }'''

    variables = {
        'owner_affiliation': owner_affiliation,
        'login': USER_NAME,
        'cursor': cursor
    }

    response = simple_request(
        graph_repos_stars_page.__name__,
        query,
        variables
    )

    user = (response.get('data') or {}).get('user') or {}
    return user.get('repositories') or {}


def recursive_loc(
    owner,
    repo_name,
    data,
    cache_comment,
    addition_total=0,
    deletion_total=0,
    my_commits=0,
    cursor=None
):
    """
    Fetches commit history in pages of 100 commits.
    """
    query_count('recursive_loc')

    query = '''
    query ($repo_name: String!, $owner: String!, $cursor: String) {
        repository(name: $repo_name, owner: $owner) {
            defaultBranchRef {
                target {
                    ... on Commit {
                        history(first: 100, after: $cursor) {
                            totalCount
                            edges {
                                node {
                                    ... on Commit {
                                        committedDate
                                    }
                                    author {
                                        user {
                                            id
                                        }
                                    }
                                    deletions
                                    additions
                                }
                            }
                            pageInfo {
                                endCursor
                                hasNextPage
                            }
                        }
                    }
                }
            }
        }
    }'''

    variables = {
        'repo_name': repo_name,
        'owner': owner,
        'cursor': cursor
    }

    try:
        response = requests.post(
            GITHUB_API,
            json={
                'query': query,
                'variables': variables
            },
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT
        )

        if response.status_code != 200:
            force_close_file(data, cache_comment)

            if response.status_code == 403:
                raise Exception(
                    'GitHub API returned 403. '
                    'You may have reached a rate or abuse limit.'
                )

            raise Exception(
                f"recursive_loc() failed with HTTP "
                f"{response.status_code}: {response.text[:2000]}"
            )

        result = response.json()

        if result.get('errors'):
            force_close_file(data, cache_comment)
            raise Exception(
                f"recursive_loc() GraphQL errors: {result['errors']}"
            )

        repository = (
            (result.get('data') or {}).get('repository') or {}
        )

        branch = repository.get('defaultBranchRef')

        # Empty repositories have no default branch.
        if not branch:
            return 0, 0, 0

        target = branch.get('target') or {}
        history = target.get('history') or {}

        return loc_counter_one_repo(
            owner,
            repo_name,
            data,
            cache_comment,
            history,
            addition_total,
            deletion_total,
            my_commits
        )

    except Exception:
        force_close_file(data, cache_comment)
        raise


def loc_counter_one_repo(
    owner,
    repo_name,
    data,
    cache_comment,
    history,
    addition_total,
    deletion_total,
    my_commits
):
    """
    Counts additions and deletions from commits authored by the user.
    """
    for edge in history.get('edges') or []:
        commit = (edge or {}).get('node') or {}
        author = commit.get('author') or {}
        author_user = author.get('user') or {}

        if author_user.get('id') == OWNER_ID:
            my_commits += 1
            addition_total += int(commit.get('additions') or 0)
            deletion_total += int(commit.get('deletions') or 0)

    page_info = history.get('pageInfo') or {}

    if not page_info.get('hasNextPage'):
        return addition_total, deletion_total, my_commits

    next_cursor = page_info.get('endCursor')

    if not next_cursor:
        return addition_total, deletion_total, my_commits

    return recursive_loc(
        owner,
        repo_name,
        data,
        cache_comment,
        addition_total,
        deletion_total,
        my_commits,
        next_cursor
    )


def loc_query(
    owner_affiliation,
    comment_size=0,
    force_cache=False,
    cursor=None,
    edges=None
):
    """
    Fetches repositories and their default branch commit counts.
    """
    query_count('loc_query')

    if edges is None:
        edges = []

    query = '''
    query ($owner_affiliation: [RepositoryAffiliation], $login: String!, $cursor: String) {
        user(login: $login) {
            repositories(first: 60, after: $cursor, ownerAffiliations: $owner_affiliation) {
                edges {
                    node {
                        ... on Repository {
                            nameWithOwner
                            defaultBranchRef {
                                target {
                                    ... on Commit {
                                        history {
                                            totalCount
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                pageInfo {
                    endCursor
                    hasNextPage
                }
            }
        }
    }'''

    variables = {
        'owner_affiliation': owner_affiliation,
        'login': USER_NAME,
        'cursor': cursor
    }

    response = simple_request(
        loc_query.__name__,
        query,
        variables
    )

    user = (response.get('data') or {}).get('user') or {}
    repositories = user.get('repositories') or {}

    edges.extend(repositories.get('edges') or [])

    page_info = repositories.get('pageInfo') or {}

    if page_info.get('hasNextPage'):
        next_cursor = page_info.get('endCursor')

        if next_cursor:
            return loc_query(
                owner_affiliation,
                comment_size,
                force_cache,
                next_cursor,
                edges
            )

    return cache_builder(
        edges,
        comment_size,
        force_cache
    )


def cache_builder(
    edges,
    comment_size,
    force_cache,
    loc_add=0,
    loc_del=0
):
    """
    Updates cached LOC values when a repository's commit count changes.
    """
    cached = True

    cache_directory = 'cache'
    os.makedirs(cache_directory, exist_ok=True)

    filename = os.path.join(
        cache_directory,
        hashlib.sha256(USER_NAME.encode('utf-8')).hexdigest() + '.txt'
    )

    try:
        with open(filename, 'r', encoding='utf-8') as file:
            data = file.readlines()

    except FileNotFoundError:
        data = []

        if comment_size > 0:
            data = [
                'This line is a comment block. Write whatever you want here.\n'
                for _ in range(comment_size)
            ]

        with open(filename, 'w', encoding='utf-8') as file:
            file.writelines(data)

    cache_comment = data[:comment_size]
    cache_data = data[comment_size:]

    if len(cache_data) != len(edges) or force_cache:
        cached = False

        flush_cache(
            edges,
            filename,
            comment_size
        )

        with open(filename, 'r', encoding='utf-8') as file:
            data = file.readlines()

        cache_comment = data[:comment_size]
        cache_data = data[comment_size:]

    # Ensure every repository has a valid cache row.
    while len(cache_data) < len(edges):
        cache_data.append('')

    for index, edge in enumerate(edges):
        node = (edge or {}).get('node') or {}
        repo_full_name = node.get('nameWithOwner')

        if not repo_full_name:
            continue

        repo_hash = hashlib.sha256(
            repo_full_name.encode('utf-8')
        ).hexdigest()

        branch = node.get('defaultBranchRef') or {}
        target = branch.get('target') or {}
        history = target.get('history') or {}

        current_commit_count = int(
            history.get('totalCount') or 0
        )

        try:
            parts = cache_data[index].split()

            old_hash = parts[0]
            old_commit_count = int(parts[1])

            valid_cache = (
                old_hash == repo_hash
                and len(parts) >= 5
            )

        except (ValueError, IndexError):
            old_commit_count = -1
            valid_cache = False

        if (
            not valid_cache
            or old_commit_count != current_commit_count
            or force_cache
        ):
            cached = False

            if current_commit_count == 0 or not branch:
                cache_data[index] = (
                    f"{repo_hash} 0 0 0 0\n"
                )

            else:
                owner, repo_name = repo_full_name.split('/', 1)

                loc = recursive_loc(
                    owner,
                    repo_name,
                    cache_data,
                    cache_comment
                )

                cache_data[index] = (
                    f"{repo_hash} "
                    f"{current_commit_count} "
                    f"{loc[2]} "
                    f"{loc[0]} "
                    f"{loc[1]}\n"
                )

    with open(filename, 'w', encoding='utf-8') as file:
        file.writelines(cache_comment)
        file.writelines(cache_data)

    for line in cache_data:
        parts = line.split()

        if len(parts) >= 5:
            loc_add += int(parts[3])
            loc_del += int(parts[4])

    return [
        loc_add,
        loc_del,
        loc_add - loc_del,
        cached
    ]


def flush_cache(edges, filename, comment_size):
    """
    Recreates the cache while preserving its comment section.
    """
    data = []

    try:
        with open(filename, 'r', encoding='utf-8') as file:
            if comment_size > 0:
                data = file.readlines()[:comment_size]

    except FileNotFoundError:
        pass

    with open(filename, 'w', encoding='utf-8') as file:
        file.writelines(data)

        for edge in edges:
            node = (edge or {}).get('node') or {}
            repo_name = node.get('nameWithOwner')

            if not repo_name:
                continue

            repo_hash = hashlib.sha256(
                repo_name.encode('utf-8')
            ).hexdigest()

            file.write(
                f"{repo_hash} 0 0 0 0\n"
            )


def add_archive():
    """
    Adds historical data from previously deleted repositories.
    """
    with open(
        'cache/repository_archive.txt',
        'r',
        encoding='utf-8'
    ) as file:
        old_data = file.readlines()

    data = old_data[7:len(old_data) - 3]

    added_loc = 0
    deleted_loc = 0
    added_commits = 0

    contributed_repos = len(data)

    for line in data:
        parts = line.split()

        if len(parts) < 5:
            continue

        repo_hash, total_commits, my_commits, *loc = parts

        added_loc += int(loc[0])
        deleted_loc += int(loc[1])

        if my_commits.isdigit():
            added_commits += int(my_commits)

    if old_data:
        try:
            added_commits += int(
                old_data[-1].split()[4][:-1]
            )
        except (IndexError, ValueError):
            pass

    return [
        added_loc,
        deleted_loc,
        added_loc - deleted_loc,
        added_commits,
        contributed_repos
    ]


def force_close_file(data, cache_comment):
    """
    Saves the current cache state before an exception.
    """
    cache_directory = 'cache'
    os.makedirs(cache_directory, exist_ok=True)

    filename = os.path.join(
        cache_directory,
        hashlib.sha256(USER_NAME.encode('utf-8')).hexdigest() + '.txt'
    )

    with open(filename, 'w', encoding='utf-8') as file:
        file.writelines(cache_comment)
        file.writelines(data)

    print(
        'Partial cache data saved to:',
        filename
    )


def stars_counter(data):
    """
    Safely counts stars, ignoring null repositories and null stargazers.
    """
    total_stars = 0

    for item in data or []:
        node = (item or {}).get('node') or {}
        stargazers = node.get('stargazers') or {}

        total_stars += int(
            stargazers.get('totalCount') or 0
        )

    return total_stars


def svg_overwrite(
    filename,
    age_data,
    commit_data,
    star_data,
    repo_data,
    contrib_data,
    follower_data,
    loc_data
):
    """
    Updates the SVG elements with GitHub account statistics.
    """
    tree = etree.parse(filename)
    root = tree.getroot()

    justify_format(root, 'commit_data', commit_data, 22)
    justify_format(root, 'star_data', star_data, 14)
    justify_format(root, 'repo_data', repo_data, 6)
    justify_format(root, 'contrib_data', contrib_data)
    justify_format(root, 'follower_data', follower_data, 10)
    justify_format(root, 'loc_data', loc_data[2], 10)
    justify_format(root, 'loc_add', loc_data[0])
    justify_format(root, 'loc_del', loc_data[1], 7)

    tree.write(
        filename,
        encoding='utf-8',
        xml_declaration=True
    )


def justify_format(root, element_id, new_text, length=0):
    """
    Formats a value and adjusts its preceding dots in the SVG.
    """
    if isinstance(new_text, int):
        new_text = f"{new_text:,}"

    new_text = str(new_text)

    find_and_replace(
        root,
        element_id,
        new_text
    )

    just_len = max(0, length - len(new_text))

    if just_len <= 2:
        dot_map = {
            0: '',
            1: ' ',
            2: '. '
        }

        dot_string = dot_map[just_len]

    else:
        dot_string = ' ' + ('.' * just_len) + ' '

    find_and_replace(
        root,
        f"{element_id}_dots",
        dot_string
    )


def find_and_replace(root, element_id, new_text):
    """
    Finds an SVG element by ID and replaces its text.
    """
    element = root.find(
        f".//*[@id='{element_id}']"
    )

    if element is not None:
        element.text = str(new_text)


def commit_counter(comment_size):
    """
    Counts commits authored by the account using the LOC cache.
    """
    total_commits = 0

    filename = os.path.join(
        'cache',
        hashlib.sha256(USER_NAME.encode('utf-8')).hexdigest() + '.txt'
    )

    with open(filename, 'r', encoding='utf-8') as file:
        data = file.readlines()

    data = data[comment_size:]

    for line in data:
        parts = line.split()

        if len(parts) >= 3:
            total_commits += int(parts[2])

    return total_commits


def user_getter(username):
    """
    Returns the account ID and creation date.
    """
    query_count('user_getter')

    query = '''
    query($login: String!) {
        user(login: $login) {
            id
            createdAt
        }
    }'''

    response = simple_request(
        user_getter.__name__,
        query,
        {'login': username}
    )

    user = (response.get('data') or {}).get('user')

    if not user:
        raise Exception(
            f"GitHub user '{username}' was not found."
        )

    return (
        {'id': user['id']},
        user['createdAt']
    )


def follower_getter(username):
    """
    Returns the account's follower count.
    """
    query_count('follower_getter')

    query = '''
    query($login: String!) {
        user(login: $login) {
            followers {
                totalCount
            }
        }
    }'''

    response = simple_request(
        follower_getter.__name__,
        query,
        {'login': username}
    )

    user = (response.get('data') or {}).get('user') or {}
    followers = user.get('followers') or {}

    return int(followers.get('totalCount') or 0)


def perf_counter(funct, *args):
    """
    Measures execution time and returns the function result.
    """
    start = time.perf_counter()
    funct_return = funct(*args)

    return (
        funct_return,
        time.perf_counter() - start
    )


def formatter(query_type, difference, funct_return=False, whitespace=0):
    """
    Prints execution time and optionally formats a returned value.
    """
    print(
        '{:<23}'.format('   ' + query_type + ':'),
        sep='',
        end=''
    )

    if difference > 1:
        print(
            '{:>12}'.format(
                '%.4f' % difference + ' s '
            )
        )
    else:
        print(
            '{:>12}'.format(
                '%.4f' % (difference * 1000) + ' ms'
            )
        )

    if whitespace:
        return f"{funct_return:,}" if isinstance(
            funct_return, int
        ) else str(funct_return)

    return funct_return


if __name__ == '__main__':
    """
    Adapted from Andrew Grant (Andrew6rant) for vyszraelhanna.
    """

    print('Calculation times:')

    # Retrieve account ID and account creation date.
    user_data, user_time = perf_counter(
        user_getter,
        USER_NAME
    )

    OWNER_ID, acc_date = user_data

    formatter(
        'account data',
        user_time
    )

    # Calculate account uptime.
    account_created = datetime.datetime.fromisoformat(
        acc_date.replace('Z', '+00:00')
    ).replace(tzinfo=None)

    age_data, age_time = perf_counter(
        daily_readme,
        account_created
    )

    formatter(
        'uptime calculation',
        age_time
    )

    # Calculate lines of code.
    total_loc, loc_time = perf_counter(
        loc_query,
        [
            'OWNER',
            'COLLABORATOR',
            'ORGANIZATION_MEMBER'
        ],
        7
    )

    if total_loc[-1]:
        formatter('LOC (cached)', loc_time)
    else:
        formatter('LOC (no cache)', loc_time)

    # Calculate commits, stars, repositories and followers.
    commit_data, commit_time = perf_counter(
        commit_counter,
        7
    )

    star_data, star_time = perf_counter(
        graph_repos_stars,
        'stars',
        ['OWNER']
    )

    repo_data, repo_time = perf_counter(
        graph_repos_stars,
        'repos',
        ['OWNER']
    )

    contrib_data, contrib_time = perf_counter(
        graph_repos_stars,
        'repos',
        [
            'OWNER',
            'COLLABORATOR',
            'ORGANIZATION_MEMBER'
        ]
    )

    follower_data, follower_time = perf_counter(
        follower_getter,
        USER_NAME
    )

    # Format LOC values.
    for index in range(len(total_loc) - 1):
        total_loc[index] = '{:,}'.format(
            total_loc[index]
        )

    # Update both SVG themes.
    svg_overwrite(
        'dark_mode.svg',
        age_data,
        commit_data,
        star_data,
        repo_data,
        contrib_data,
        follower_data,
        total_loc[:-1]
    )

    svg_overwrite(
        'light_mode.svg',
        age_data,
        commit_data,
        star_data,
        repo_data,
        contrib_data,
        follower_data,
        total_loc[:-1]
    )

    # Display total execution time.
    total_time = (
        user_time
        + age_time
        + loc_time
        + commit_time
        + star_time
        + repo_time
        + contrib_time
        + follower_time
    )

    print(
        '\nTotal function time:',
        '{:.4f} s'.format(total_time)
    )

    print(
        '\nTotal GitHub GraphQL API calls:',
        sum(QUERY_COUNT.values())
    )

    for funct_name, count in QUERY_COUNT.items():
        print(
            '{:<28}'.format('   ' + funct_name + ':'),
            '{:>6}'.format(count)
        )
