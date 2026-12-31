from dataclasses import dataclass
import logging
import os.path
from queue import Queue, Empty
from threading import Thread
import time
from typing import Iterable, List

from .mp3player import MP3MusicPlayer
from .mpvmusicplayer import MPVMusicPlayer
from .playerinterface import CurrentStatusStrings, PlayerInterface

from ..backend.downloadinfo import DownloadInfo
from ..database.schema import Track


@dataclass(frozen=True)
class QueuedTrack:
    filepath: str
    trackid: int  # negative for YouTube files; non-negative for Tracks from the database
    artist: str
    title: str
    artwork: str | None


class ControlAction:
    PAUSE = 'pause'
    PLAY = 'play'
    RESUME = 'resume'
    SET_VOLUME = 'volume'
    STOP = 'stop'


class FilePlayerControl(Thread):
    def __init__(self, parent: 'FilePlayer'):
        super().__init__(name='File player control thread', target=self.run, daemon=True)
        self.parent = parent
        self._queue = Queue()
        self.current_player: MP3MusicPlayer | MPVMusicPlayer | None = None
        self.now_playing = None
        self.start()

    def has_player(self) -> bool:
        return self.current_player is not None

    def queue_action(self, action, arg1=None, arg2=None):
        self._queue.put((action, arg1, arg2))

    def run(self):
        """
        Do the work of launching an appropriate player for the given file,
        including stopping any current player.
        Returns True if it started playing successfully.
        Returns False if the file doesn't exist, and leaves the
        current status in an indeterminate state. Either call again with a
        different file, or call stop()
        """
        while True:
            try:
                (action, arg1, arg2) = self._queue.get(timeout=1)
            except Empty:
                continue
            match action:
                case ControlAction.PAUSE:
                    self.pause()
                case ControlAction.PLAY:
                    self.play(arg1, arg2)
                case ControlAction.RESUME:
                    self.resume()
                case ControlAction.SET_VOLUME:
                    self.set_volume(arg1)
                case ControlAction.STOP:
                    self.stop()

    def pause(self):
        """Pause"""
        logging.debug("FilePlayerControl.pause")
        if self.current_player:
            self.current_player.pause()

    def play(self, filename: str, wait_for_old_player: bool):
        """Play the given file"""
        logging.debug(f"FilePlayerControl.play {filename}")
        self.now_playing = filename
        was_playing = self.stop()
        if was_playing and wait_for_old_player:
            time.sleep(1)
        logging.debug(f"Playing {filename}")
        if filename.endswith('.mp3'):
            self.current_player = MP3MusicPlayer(self)
            self.current_player.play_song(filename)
            self.current_player.set_volume(self.parent.current_volume)
        else:
            self.current_player = MPVMusicPlayer(self, self.parent.current_volume)
            self.current_player.play_song(filename)

    def resume(self):
        """Resume"""
        logging.debug("FilePlayerControl.resume")
        if self.current_player:
            self.current_player.resume()

    def set_volume(self, volume: int):
        """Set volume"""
        logging.debug(f"FilePlayerControl.set_volume {volume}")
        if self.current_player:
            self.current_player.set_volume(volume)

    def stop(self) -> bool:
        """Stop the music player"""
        logging.debug("FilePlayerControl.stop")
        if not self.current_player:
            return False
        self.current_player.stop()
        self.current_player = None
        return True

    # callbacks

    def on_music_end(self, was_playing: str):
        logging.debug(f"on_music_end: ended: {was_playing}, now_playing: {self.now_playing}")
        if was_playing == self.now_playing:
            # Only notify the parent, to play the next track from the queue,
            # if the track that has ended is the track we still wanted to be playing.
            # I.e. suppress any on_music_end notification that happens around the time
            # that we're transitioning from one track to another.
            self.parent.on_music_end()


class FilePlayer(PlayerInterface):
    def __init__(self,
                 queue: List[Track] | None = None,
                 identifier: str = ''):
        super().__init__(has_queue=True)
        self.queue: List[QueuedTrack] = []
        self.current_tracklist_identifier = identifier
        self.control_thread = FilePlayerControl(self)
        self.set_queue(queue, identifier)

    @property
    def current_track(self) -> QueuedTrack | None:
        return None if self.current_track_index is None else self.queue[self.current_track_index]

    @property
    def number_of_tracks(self) -> int | None:
        return len(self.queue) if self.queue else None

    @property
    def visible_queue(self):
        return [] if self.current_track_index is None else self.queue[self.current_track_index:]

    def clear_queue(self):
        self.stop()
        self.queue = []
        self.current_track_index = None

    def set_queue(self,
                  new_queue: Iterable[DownloadInfo | Track] | None,
                  identifier: str, start_playing: bool = True):
        if new_queue:
            currently_playing = None if (self.current_track_index is None) else self.queue[self.current_track_index]
            self.queue = []
            for item in new_queue:
                if isinstance(item, DownloadInfo):
                    queue_item = QueuedTrack(str(item.filepath),
                                             item.fake_trackid,
                                             item.artist,
                                             item.title,
                                             item.artwork)
                else:
                    queue_item = QueuedTrack(item.Filepath,
                                             item.Id,
                                             item.Artist,
                                             item.Title,
                                             None)
                self.queue.append(queue_item)
            self.current_track_index = 0  # invariant: the index of the *currently playing* song
            if start_playing and ((not currently_playing) or (currently_playing.trackid != self.queue[0].trackid)):
                self.play_from_real_queue_index(0)
        else:
            self.clear_queue()
        self.current_tracklist_identifier = identifier

    def add_to_queue(self, filepath: str, track_id: int, artist: str, title: str, artwork_uri: str | None):
        self.queue.append(QueuedTrack(filepath, track_id, artist, title, artwork_uri))
        self.current_tracklist_identifier = "/queue/"
        # If this is the first item in the queue, start playing
        if self.current_track_index is None:
            self.play_from_real_queue_index(0)

    def remove_from_queue(self, index: int, trackid: int):
        """
        Remove the element from the player queue if it matches both index and trackid
        (avoiding the problem of the player moving onto the next track between getting the
        queue and issuing the request to delete from the queue)
        index is 0-based, representing the index into the remaining part of the queue
        trackid is the numeric track id
        """
        if self.current_track_index is not None:
            index += self.current_track_index
        if 0 <= index < len(self.queue) and self.queue[index].trackid == trackid:
            self.queue.pop(index)
            if (self.current_track_index is not None) and (self.current_track_index >= len(self.queue)):
                # We have just deleted the last item in the queue
                self.stop()
                self.clear_queue()
            elif index == self.current_track_index:
                # We just deleted the currently playing track, so jump to the next track
                # (which might result in us stopping playing completely).
                # But, the next track is at the same index we're already at -
                # we've just deleted from the list
                self.play_from_real_queue_index(self.current_track_index)
            return True
        return False

    def play_from_apparent_queue_index(self,
                                       index,
                                       trackid: int | None = None):
        """
        Play from the *apparent* queue index, which is not necessarily the same as the real
        queue index. The real queue index is the list of files, eg tracks of an album.
        Items get removed from the apparent queue, as the index moves through the queue.
        """
        if self.current_track_index is not None:
            index += self.current_track_index
        return self.play_from_real_queue_index(index, trackid)

    def play_from_real_queue_index(self,
                                   index,
                                   trackid: int | None = None,
                                   wait_for_old_player: bool = True):
        """
        Play from the given index
        trackid, if given, acts as a sanity check that the desired track is going to be played.
        If the queue at index doesn't match the given trackid, the queue is checked +/- 1,
        to allow for concurrent actions, the request coinciding with the end of a track, etc.
        If the given file cannot be played, automatically moves to the next in
        Returns False if the sanity checks fail
        Returns True if it started playing a track
        """
        if trackid is not None:
            # pre-flight sanity check: inc/dec index to find the desired track
            if not ((0 <= index < len(self.queue)) and (self.queue[index].trackid == trackid)):
                if (index > 0) and (self.queue[index - 1].trackid == trackid):
                    index -= 1
                elif (index < len(self.queue) - 1) and (self.queue[index + 1].trackid == trackid):
                    index += 1
                else:
                    # We failed the sanity check - couldn't find the requested track
                    return False
        started = False
        while 0 <= index < len(self.queue):
            logging.debug("play_from_real_queue_index: %d: %s", index, self.queue[index].filepath)
            started = self._play_song(self.queue[index].filepath, wait_for_old_player)
            if started:
                self.current_track_index = index
                self.current_status = 'playing'
                self.send_now_playing_update()
                return True
            index += 1
        self.stop()
        return False

    def _play_song(self, filename: str, wait_for_old_player: bool) -> bool:
        if not os.path.isfile(filename):
            logging.warning(f"Skipping missing file {filename}")
            return False
        self.control_thread.queue_action(ControlAction.PLAY, filename, wait_for_old_player)
        return True

    def next(self, wait_for_old_player=True):
        # play the next song in the queue
        if self.current_track_index is None:
            return
        logging.debug("FilePlayer.next")
        if self.current_track_index + 1 < len(self.queue):
            self.play_from_real_queue_index(self.current_track_index + 1,
                                            wait_for_old_player=wait_for_old_player)
        else:
            self.stop()
            self.clear_queue()

    def prev(self):
        if self.current_track_index is None:
            return
        self.play_from_real_queue_index(max(0, self.current_track_index - 1))

    # Wrapper over the lower-layer interface via the control thread

    def pause(self):
        logging.debug("FilePlayer.pause")
        self.control_thread.queue_action(ControlAction.PAUSE)
        if self.control_thread.has_player():
            self.current_status = CurrentStatusStrings.PAUSED
        else:
            self.current_status = CurrentStatusStrings.STOPPED
        self.send_now_playing_update()

    def resume(self) -> bool:
        logging.debug("FilePlayer.resume")
        self.control_thread.queue_action(ControlAction.RESUME)
        if self.control_thread.has_player():
            self.current_status = CurrentStatusStrings.PLAYING
            rtn = True
        else:
            self.current_status = CurrentStatusStrings.STOPPED
            rtn = False
        self.send_now_playing_update()
        return rtn

    def set_volume(self, volume: int):
        logging.debug(f"FilePlayer.set_volume {volume}")
        self.control_thread.queue_action(ControlAction.SET_VOLUME, volume)
        self.current_volume = volume

    def stop(self):
        self.control_thread.queue_action(ControlAction.STOP)
        self.current_tracklist_identifier = ''
        self.current_status = CurrentStatusStrings.STOPPED
        self.current_track_index = None
        self.send_now_playing_update()

    # callbacks
    def on_music_end(self):
        # maybe flush the queue at the end??
        logging.debug("FilePlayer.on_music_end")
        self.next(wait_for_old_player=False)
