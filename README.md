# AzureDevOps-RecycleBin-Cleaner

A Python script that lists and permanently deletes Git repositories in the Azure DevOps Recycle Bin.

> **Warning:** Deleting a repository from the Recycle Bin can't be undone. Azure DevOps deletes repositories permanently after 30 days in the Recycle Bin. You only need this script if you can't wait.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Setup](#setup)
- [How to Use](#how-to-use)
- [Options](#options)
- [JSON File](#json-file)
- [Exit Codes](#exit-codes)
- [API Endpoints](#api-endpoints)
- [License](#license)

## Prerequisites

1. **Python 3.8 or higher** and the `requests` package.
2. **Azure DevOps Personal Access Token (PAT)** with the scope **Code (Read, write, & manage)**. For a dry run, **Code (Read)** is enough.
3. **Delete repository** permission for the repositories you want to delete.

## Setup

```bash
git clone https://github.com/Timohone/azure-devops-repo-recycle-bin-cleaner
cd azure-devops-repo-recycle-bin-cleaner
pip install requests
```

The script reads the PAT from the environment variable `AZURE_DEVOPS_PAT`. If it isn't set, the script asks for it with a hidden prompt. You can't pass the PAT as an argument, because arguments end up in the shell history.

## How to Use

### Step 1: Dry run

```bash
python empty_devops_recycle_bin.py --organization my-org --project my-project
```

This reads the Recycle Bin of the project and prints the name, ID, deletion date and the person who deleted each repository. It deletes nothing.

### Step 2: Choose what to delete

Use `--exclude` to keep repositories, or `--only` to select some. Both take names or IDs.

```bash
python empty_devops_recycle_bin.py --organization my-org --project my-project --exclude old-repo-1
```

If a name or ID isn't in the list, the script stops. A typo can't delete a repository you wanted to keep. If several deleted repositories have the same name, the name matches all of them. Use the ID to pick one.

### Step 3: Delete

Add `--delete` to the same command. The script prints the list again and asks you to type the project name.

```bash
python empty_devops_recycle_bin.py --organization my-org --project my-project --exclude old-repo-1 --delete
```

## Options

| Option | Description |
|---|---|
| `--organization` | Organization name, required |
| `--project` | Project name, required |
| `--only NAME_OR_ID ...` | Select only these repositories |
| `--exclude NAME_OR_ID ...` | Keep these repositories |
| `--from-file PATH` | Read the repositories from a JSON file instead of the API |
| `--delete` | Delete the selected repositories after a confirmation |
| `--base-url` | Default `https://dev.azure.com` |
| `--api-version` | Default `7.1` |
| `--timeout` | Seconds per request, default 30 |

## JSON File

With `--from-file`, the script reads a saved API response or a file you wrote by hand. Each entry in `value` needs a valid `id`. `deleted_repos.json` is a sample with made-up IDs.

The script doesn't check if the file is up to date. Do a dry run first.

## Exit Codes

| Code | Meaning |
|---|---|
| 0 | Dry run finished, or all selected repositories were deleted |
| 1 | An error, a failed deletion or a wrong confirmation |
| 2 | Wrong arguments |

## API Endpoints

```
GET https://dev.azure.com/{organization}/{project}/_apis/git/recycleBin/repositories?api-version=7.1
DELETE https://dev.azure.com/{organization}/{project}/_apis/git/recycleBin/repositories/{repositoryId}?api-version=7.1
```

Microsoft documents status 200 for a successful deletion. The script accepts 200 and 204.

## License

This project is licensed under the MIT License. See the `LICENSE` file for details.
